from flask import Blueprint, request
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from config import db
from equipamentos.maquina.maquina_model import (
    Maquina, validar_nome_maquina, validar_s_tag, validar_status,
    validar_internet, validar_data, validar_coerencia_datas, validar_observacoes,
)
from equipamentos.nobreak.nobreak_model import Nobreak
from especificacoes.modelo_maquina.modelo_maquina_model import ModeloMaquina
from catalogos.sistema_operacional.sistema_operacional_model import SistemaOperacional
from pessoas.colaboradores.colaboradores_model import Colaboradores
from perifericos.monitor.monitor_model import Monitor
from perifericos.teclado.teclado_model import Teclado
from perifericos.mouse.mouse_model import Mouse
from localizacao.mesa.mesa_model import Mesa
from componentes.memoria_ram.memoria_ram_model import MemoriaRam
from componentes.armazenamento.armazenamento_model import Armazenamento
from componentes.processador.processador_model import Processador
from auditoria.auditoria_helper import registrar_auditoria
from pessoas.auth.decorators import apenas_ti

from componentes.status_helper import (
    propagar_maquina_nao_em_uso, propagar_maquina_em_uso,
    desalocar_tudo_da_maquina, sincronizar_componentes,
)

maquina_bp = Blueprint('maquina_routes', __name__, url_prefix='/maquinas')

CHAVES_ESTRANGEIRAS = {
    'modelo_id': (ModeloMaquina, 'o modelo da máquina', True),
    'colaborador_id': (Colaboradores, 'o colaborador', False),
    'nobreak_id': (Nobreak, 'o nobreak', False),
    'sistema_operacional_id': (SistemaOperacional, 'o sistema operacional', False),
    'monitor_id': (Monitor, 'o monitor', False),
    'monitor_secundario_id': (Monitor, 'o monitor secundário', False),
    'teclado_id': (Teclado, 'o teclado', False),
    'mouse_id': (Mouse, 'o mouse', False),
}

PERIFERICOS_EXCLUSIVOS = {
    'monitor_id': (Monitor, ('monitor_id', 'monitor_secundario_id')),
    'monitor_secundario_id': (Monitor, ('monitor_id', 'monitor_secundario_id')),
    'teclado_id': (Teclado, ('teclado_id',)),
    'mouse_id': (Mouse, ('mouse_id',)),
}

STATUS_INDISPONIVEIS = ('sucata', 'inativo')

CAMPOS_DATA = {
    'data_compra': 'A data de compra',
    'fim_garantia': 'O fim da garantia',
    'data_manutencao': 'A data da manutenção',
}

CAMPOS_COMPONENTES = ('memorias_ram_ids', 'armazenamentos_ids', 'processadores_ids')

CAMPOS_EDITAVEIS = (
    'nome', 's_tag', 'status', 'internet', 'observacoes', 'mesa_id',
    *CAMPOS_DATA, *CHAVES_ESTRANGEIRAS, *CAMPOS_COMPONENTES,
)

# ────────────────────────────────────────────────────────────
#  Validadores
# ────────────────────────────────────────────────────────────

def validar_chave_estrangeira(campo, valor):
    modelo, descricao, obrigatorio = CHAVES_ESTRANGEIRAS[campo]

    if valor is None or (isinstance(valor, str) and not valor.strip()):
        if obrigatorio:
            return None, ({'error': f'O campo {campo} é obrigatório e deve ser o id de {descricao}.'}, 400)
        return None, None

    if isinstance(valor, str) and valor.strip().isdigit():
        valor = int(valor.strip())

    if isinstance(valor, bool) or not isinstance(valor, int):
        return None, ({'error': f'O campo {campo} deve ser o id (número inteiro) de {descricao}.'}, 400)

    if not db.session.get(modelo, valor):
        return None, ({'error': f'Não existe {descricao} com o id {valor}.'}, 400)

    return valor, None


def validar_mesa_id(mesa_id, maquina_id=None):
    if mesa_id is None or mesa_id == '':
        return None, None
    if isinstance(mesa_id, str) and mesa_id.strip().isdigit():
        mesa_id = int(mesa_id)
    if isinstance(mesa_id, bool) or not isinstance(mesa_id, int):
        return None, ({'error': 'mesa_id deve ser inteiro ou null.'}, 400)
    mesa = db.session.get(Mesa, mesa_id)
    if not mesa:
        return None, ({'error': f'Não existe mesa com o id {mesa_id}.'}, 400)
    if mesa.maquina_id and (maquina_id is None or mesa.maquina_id != maquina_id):
        return None, ({'error': f'A mesa "{mesa.nome}" já está ocupada por outra máquina.'}, 409)
    return mesa, None


def validar_equipamentos(final, campos_a_checar, id_atual=None):
    if final['monitor_secundario_id'] and not final['monitor_id']:
        return {'error': 'Não é possível definir o monitor secundário sem o monitor principal.'}, 400
    if final['monitor_id'] and final['monitor_id'] == final['monitor_secundario_id']:
        return {'error': 'O monitor principal e o secundário não podem ser o mesmo monitor.'}, 400

    for campo in campos_a_checar:
        if campo not in PERIFERICOS_EXCLUSIVOS or not final[campo]:
            continue
        modelo, colunas = PERIFERICOS_EXCLUSIVOS[campo]
        valor = final[campo]

        item = db.session.get(modelo, valor)
        if item.status in STATUS_INDISPONIVEIS:
            return {'error': f'O {campo.replace("_id", "").replace("_", " ")} informado está com status "{item.status}" e não pode ser vinculado.'}, 400

        query = Maquina.query.filter(or_(*[getattr(Maquina, c) == valor for c in colunas]))
        if id_atual:
            query = query.filter(Maquina.id != id_atual)
        outra = query.first()
        if outra:
            return {'error': f'Esse equipamento já está vinculado à máquina "{outra.nome}".'}, 409

    return None


def _aplicar_mesa(maquina, mesa):
    Mesa.query.filter_by(maquina_id=maquina.id).update({'maquina_id': None})
    if mesa:
        mesa.maquina_id = maquina.id


# ────────────────────────────────────────────────────────────
#  Periféricos (FK em Máquina)
# ────────────────────────────────────────────────────────────

PERIFERICOS_FK = {
    'monitor_id':            ('monitor',            Monitor),
    'monitor_secundario_id': ('monitor_secundario', Monitor),
    'teclado_id':            ('teclado',            Teclado),
    'mouse_id':              ('mouse',              Mouse),
}


def _aplicar_perifericos(maquina, novos):
    """Sincroniza status dos periféricos ao trocar as FKs na Máquina."""
    for campo, (rel, modelo) in PERIFERICOS_FK.items():
        if campo not in novos:
            continue
        antigo = getattr(maquina, rel)
        novo_id = novos[campo]

        # Solta o antigo, se mudou e não está no outro slot de monitor
        if antigo and (novo_id is None or antigo.id != novo_id):
            ainda_em_uso_no_outro_slot = False
            if rel in ('monitor', 'monitor_secundario'):
                outro_rel = 'monitor_secundario' if rel == 'monitor' else 'monitor'
                outro = getattr(maquina, outro_rel)
                # considera o estado APÓS aplicar novos (outro slot pode ter mudado também)
                outro_id_final = novos.get(f'{outro_rel}_id', outro.id if outro else None)
                ainda_em_uso_no_outro_slot = (outro_id_final == antigo.id)

            if antigo.status != 'sucata' and not ainda_em_uso_no_outro_slot:
                antigo.status = 'livre'

        # Aloca o novo
        if novo_id:
            novo = db.session.get(modelo, novo_id)
            if novo and novo.status in ('livre', 'sobrando'):
                novo.status = 'em_uso' if maquina.status == 'em_uso' else 'livre'


# ────────────────────────────────────────────────────────────
#  Componentes internos (FK no componente)
# ────────────────────────────────────────────────────────────

COMPONENTES_MAP = {
    'memorias_ram_ids':   MemoriaRam,
    'armazenamentos_ids': Armazenamento,
    'processadores_ids':  Processador,
}


def _validar_ids_componentes(campo, ids):
    """Valida lista de IDs. Retorna (lista_normalizada, erro)."""
    if ids is None:
        return None, None
    if not isinstance(ids, list):
        return None, ({'error': f'{campo} deve ser uma lista de IDs.'}, 400)
    modelo = COMPONENTES_MAP[campo]
    ids_int = []
    for v in ids:
        if isinstance(v, str) and v.strip().isdigit():
            v = int(v.strip())
        if isinstance(v, bool) or not isinstance(v, int):
            return None, ({'error': f'{campo}: "{v}" não é um id válido.'}, 400)
        if not db.session.get(modelo, v):
            return None, ({'error': f'{campo}: componente {v} não existe.'}, 400)
        ids_int.append(v)
    return ids_int, None


def _aplicar_componentes(maquina, memorias_ids, armazenamentos_ids, processadores_ids):
    """Sincroniza listas de componentes internos alocados à máquina."""
    sincronizar_componentes(maquina, MemoriaRam, memorias_ids)
    sincronizar_componentes(maquina, Armazenamento, armazenamentos_ids)
    sincronizar_componentes(maquina, Processador, processadores_ids)


# ────────────────────────────────────────────────────────────
#  Endpoints
# ────────────────────────────────────────────────────────────

@maquina_bp.route('/', methods=['POST'])
@apenas_ti
def adicionar_maquina():
    dados = request.get_json(silent=True) or {}
    campos = {}

    campos['nome'], erro = validar_nome_maquina(dados.get('nome'))
    if erro: return erro

    campos['s_tag'], erro = validar_s_tag(dados.get('s_tag'))
    if erro: return erro

    campos['status'], erro = validar_status(dados.get('status', 'em_uso'))
    if erro: return erro

    campos['internet'], erro = validar_internet(dados.get('internet', True))
    if erro: return erro

    campos['observacoes'], erro = validar_observacoes(dados.get('observacoes'))
    if erro: return erro

    for campo, rotulo in CAMPOS_DATA.items():
        campos[campo], erro = validar_data(dados.get(campo), rotulo)
        if erro: return erro

    erro = validar_coerencia_datas(campos['data_compra'], campos['fim_garantia'], campos['data_manutencao'])
    if erro: return erro

    for campo in CHAVES_ESTRANGEIRAS:
        campos[campo], erro = validar_chave_estrangeira(campo, dados.get(campo))
        if erro: return erro

    erro = validar_equipamentos(campos, campos_a_checar=PERIFERICOS_EXCLUSIVOS)
    if erro: return erro

    mesa, erro = validar_mesa_id(dados.get('mesa_id'), maquina_id=None)
    if erro: return erro

    mems_ids = dados.get('memorias_ram_ids')
    arms_ids = dados.get('armazenamentos_ids')
    procs_ids = dados.get('processadores_ids')

    mems_ids, erro = _validar_ids_componentes('memorias_ram_ids', mems_ids)
    if erro: return erro
    arms_ids, erro = _validar_ids_componentes('armazenamentos_ids', arms_ids)
    if erro: return erro
    procs_ids, erro = _validar_ids_componentes('processadores_ids', procs_ids)
    if erro: return erro

    try:
        nova = Maquina(**campos)
        db.session.add(nova)
        db.session.flush()

        _aplicar_mesa(nova, mesa)
        _aplicar_componentes(nova, mems_ids, arms_ids, procs_ids)

        # Periféricos recém-vinculados -> em_uso
        perifericos_enviados = {c: campos[c] for c in PERIFERICOS_FK if campos.get(c)}
        _aplicar_perifericos(nova, perifericos_enviados)

        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Já existe uma máquina com esse nome ou service tag.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao cadastrar a máquina.'}, 500

    registrar_auditoria(
        acao='criou',
        entidade='maquina',
        entidade_id=nova.id,
        descricao=f'Criou a máquina "{nova.nome}"',
    )

    return {'mensagem': 'Nova máquina cadastrada com sucesso', 'maquina': nova.to_dict()}, 201


@maquina_bp.route('/', methods=['GET'])
@apenas_ti
def listar_maquinas():
    query = Maquina.query

    status = request.args.get('status')
    if status:
        status, erro = validar_status(status)
        if erro: return erro
        query = query.filter(Maquina.status == status)

    colaborador_id = request.args.get('colaborador_id')
    if colaborador_id:
        if not colaborador_id.isdigit():
            return {'error': 'colaborador_id deve ser um número inteiro.'}, 400
        query = query.filter(Maquina.colaborador_id == int(colaborador_id))

    maquinas = query.order_by(Maquina.nome).all()
    return [m.to_dict() for m in maquinas], 200


@maquina_bp.route('/<int:id>', methods=['GET'])
@apenas_ti
def obter_maquina(id):
    maquina = db.get_or_404(Maquina, id)
    return maquina.to_dict(), 200


@maquina_bp.route('/<int:id>', methods=['PATCH'])
@apenas_ti
def atualizar_maquina(id):
    maquina = db.get_or_404(Maquina, id)
    dados = request.get_json(silent=True) or {}

    if not any(campo in dados for campo in CAMPOS_EDITAVEIS):
        return {'error': 'Nenhum campo para atualizar foi informado.'}, 400

    novos = {}

    if 'nome' in dados:
        novos['nome'], erro = validar_nome_maquina(dados['nome'], id_atual=id)
        if erro: return erro

    if 's_tag' in dados:
        novos['s_tag'], erro = validar_s_tag(dados['s_tag'], id_atual=id)
        if erro: return erro

    if 'status' in dados:
        novos['status'], erro = validar_status(dados['status'])
        if erro: return erro

    if 'internet' in dados:
        novos['internet'], erro = validar_internet(dados['internet'])
        if erro: return erro

    if 'observacoes' in dados:
        novos['observacoes'], erro = validar_observacoes(dados['observacoes'])
        if erro: return erro

    for campo, rotulo in CAMPOS_DATA.items():
        if campo in dados:
            novos[campo], erro = validar_data(dados[campo], rotulo)
            if erro: return erro

    for campo in CHAVES_ESTRANGEIRAS:
        if campo in dados:
            novos[campo], erro = validar_chave_estrangeira(campo, dados[campo])
            if erro: return erro

    final = {c: novos.get(c, getattr(maquina, c)) for c in CAMPOS_EDITAVEIS if c not in ('mesa_id', *CAMPOS_COMPONENTES)}

    erro = validar_coerencia_datas(final['data_compra'], final['fim_garantia'], final['data_manutencao'])
    if erro: return erro

    alterados = [c for c in PERIFERICOS_EXCLUSIVOS if c in novos and novos[c] != getattr(maquina, c)]
    erro = validar_equipamentos(final, campos_a_checar=alterados, id_atual=id)
    if erro: return erro

    mesa = None
    mesa_enviada = 'mesa_id' in dados
    if mesa_enviada:
        mesa, erro = validar_mesa_id(dados['mesa_id'], maquina_id=maquina.id)
        if erro: return erro

    mems_ids = dados.get('memorias_ram_ids')
    arms_ids = dados.get('armazenamentos_ids')
    procs_ids = dados.get('processadores_ids')

    mems_ids, erro = _validar_ids_componentes('memorias_ram_ids', mems_ids)
    if erro: return erro
    arms_ids, erro = _validar_ids_componentes('armazenamentos_ids', arms_ids)
    if erro: return erro
    procs_ids, erro = _validar_ids_componentes('processadores_ids', procs_ids)
    if erro: return erro

    # Guarda status antigo ANTES do setattr
    status_antigo = maquina.status
    novo_status = novos.get('status', status_antigo)

    try:
        for campo, valor in novos.items():
            setattr(maquina, campo, valor)

        if mesa_enviada:
            _aplicar_mesa(maquina, mesa)

        # Periféricos primeiro (solta antigos / aloca novos)
        _aplicar_perifericos(maquina, {c: novos[c] for c in PERIFERICOS_FK if c in novos})

        # Componentes internos
        _aplicar_componentes(maquina, mems_ids, arms_ids, procs_ids)

        # Propagação de status da máquina (por último, sobrescreve conforme regra)
        if novo_status == 'em_uso' and status_antigo != 'em_uso':
            propagar_maquina_em_uso(maquina)
        elif novo_status != 'em_uso' and status_antigo == 'em_uso':
            propagar_maquina_nao_em_uso(maquina)

        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Já existe uma máquina com esse nome ou service tag.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao atualizar a máquina.'}, 500

    registrar_auditoria(
        acao='atualizou',
        entidade='maquina',
        entidade_id=maquina.id,
        descricao=f'Atualizou a máquina "{maquina.nome}"',
    )

    return {'mensagem': 'Máquina atualizada com sucesso', 'maquina': maquina.to_dict()}, 200


@maquina_bp.route('/<int:id>', methods=['DELETE'])
@apenas_ti
def deletar_maquina(id):
    maquina = db.get_or_404(Maquina, id)

    try:
        desalocar_tudo_da_maquina(maquina)
        db.session.delete(maquina)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Não é possível deletar essa máquina, pois ela está vinculada a outros registros.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao deletar a máquina.'}, 500

    registrar_auditoria(
        acao='deletou',
        entidade='maquina',
        entidade_id=id,
        descricao=f'Deletou a máquina "{maquina.nome}"',
    )

    return {'mensagem': 'Máquina deletada com sucesso.'}, 200