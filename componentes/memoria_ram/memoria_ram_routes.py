from flask import Blueprint, request
from config import db
from componentes.memoria_ram.memoria_ram_model import MemoriaRam, validar_quantidade
from equipamentos.maquina.maquina_model import Maquina
from pessoas.auth.decorators import apenas_ti
from catalogos.tipo_memoria_ram.tipo_memoria_ram_model import TipoMemoria
from componentes.status_helper import marcar_sucata_manual
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from auditoria.auditoria_helper import registrar_auditoria

memoria_ram_bp = Blueprint('memoria_ram_routes', __name__, url_prefix='/memorias-ram')

STATUS_VALIDOS = {'livre', 'em_uso', 'sucata', 'sobrando'}

def validar_status(status):
    if not isinstance(status, str):
        return None, ({'error': f'Status inválido. Use um de: {", ".join(sorted(STATUS_VALIDOS))}.'}, 400)
    status = status.strip().lower().replace(' ', '_')
    if status not in STATUS_VALIDOS:
        return None, ({'error': f'Status inválido. Use um de: {", ".join(sorted(STATUS_VALIDOS))}.'}, 400)
    return status, None

def validar_tipo_memoria_ram_id(tipo_id):
    if isinstance(tipo_id, bool) or not isinstance(tipo_id, int):
        return None, ({'error': 'O tipo de memória é obrigatório e deve ser o id (número inteiro) de um tipo.'}, 400)
    if not db.session.get(TipoMemoria, tipo_id):
        return None, ({'error': 'Esse tipo de memória não existe ou não foi cadastrado.'}, 400)
    return tipo_id, None

def validar_maquina_id_e_slots(maquina_id, id_ram_atual=None):
    if maquina_id is None:
        return None, None
    if isinstance(maquina_id, bool) or not isinstance(maquina_id, int):
        return None, ({'error': 'maquina_id deve ser um número inteiro.'}, 400)

    maquina = db.session.get(Maquina, maquina_id)
    if not maquina:
        return None, ({'error': f'Não existe máquina com o id {maquina_id}.'}, 400)

    if id_ram_atual:
        ram_atual = db.session.get(MemoriaRam, id_ram_atual)
        if ram_atual and ram_atual.status == 'sucata':
            return None, ({'error': 'Memória em sucata não pode ser realocada.'}, 400)

    slots_totais = maquina.modelo.slots_ram_total if (maquina.modelo and maquina.modelo.slots_ram_total) else 2

    query = MemoriaRam.query.filter_by(maquina_id=maquina_id)
    if id_ram_atual:
        query = query.filter(MemoriaRam.id != id_ram_atual)

    slots_usados = query.count()
    if slots_usados >= slots_totais:
        return None, ({'error': f'Limite de slots de RAM ({slots_totais}) atingido para esta máquina.'}, 400)

    return maquina_id, None

@memoria_ram_bp.route('/', methods=['POST'])
@apenas_ti
def adicionar_memoria_ram():
    dados = request.get_json(silent=True) or {}

    quantidade, erro = validar_quantidade(dados.get('quantidade'))
    if erro:
        return erro

    tipo_id, erro = validar_tipo_memoria_ram_id(dados.get('tipo_memoria_ram_id'))
    if erro:
        return erro

    status, erro = validar_status(dados.get('status', 'livre'))
    if erro:
        return erro

    maquina_id, erro = validar_maquina_id_e_slots(dados.get('maquina_id'))
    if erro:
        return erro

    if maquina_id and status in ('livre', 'sobrando'):
        status = 'em_uso'

    if maquina_id and status in ('livre', 'sobrando'):
        maquina = db.session.get(Maquina, maquina_id)
        if maquina and maquina.status == 'em_uso':
            status = 'em_uso'

    try:
        nova = MemoriaRam(quantidade=quantidade, tipo_memoria_ram_id=tipo_id, status=status, maquina_id=maquina_id)
        db.session.add(nova)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Não foi possível cadastrar a memória RAM. Verifique os dados informados.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao cadastrar a memória RAM.'}, 500

    registrar_auditoria(
        acao = "criou",
        entidade = "memoria ram",
        entidade_id = nova.id,
        descricao = f"Adicionou uma nova memoria ram {nova.quantidade}GB"
    )

    return {'mensagem': 'Nova memória RAM cadastrada com sucesso', 'memoria_ram': nova.to_dict()}, 201

@memoria_ram_bp.route('/', methods=['GET'])
@apenas_ti
def listar_memorias_ram():
    memorias = MemoriaRam.query.all()
    return [m.to_dict() for m in memorias], 200

@memoria_ram_bp.route('/<int:id>', methods=['GET'])
@apenas_ti
def obter_memoria_ram(id):
    memoria = MemoriaRam.query.get_or_404(id)
    return memoria.to_dict(), 200

@memoria_ram_bp.route('/<int:id>', methods=['PATCH'])
@apenas_ti
def atualizar_memoria_ram(id):
    memoria = MemoriaRam.query.get_or_404(id)
    dados = request.get_json(silent=True) or {}

    if not any(campo in dados for campo in ('quantidade', 'tipo_memoria_ram_id', 'status', 'maquina_id')):
        return {'error': 'Nenhum campo para atualizar foi informado.'}, 400

    if 'quantidade' in dados:
        quantidade, erro = validar_quantidade(dados['quantidade'])
        if erro:
            return erro
        memoria.quantidade = quantidade

    if 'tipo_memoria_ram_id' in dados:
        tipo_id, erro = validar_tipo_memoria_ram_id(dados['tipo_memoria_ram_id'])
        if erro:
            return erro
        memoria.tipo_memoria_ram_id = tipo_id

    if 'maquina_id' in dados:
        maquina_id, erro = validar_maquina_id_e_slots(dados['maquina_id'], id_ram_atual=id)
        if erro:
            return erro
        memoria.maquina_id = maquina_id
        if maquina_id and memoria.status in ('livre', 'sobrando'):
            maquina = db.session.get(Maquina, maquina_id)
            if maquina and maquina.status == 'em_uso':
                memoria.status = 'em_uso'
            else:
                memoria.status = 'livre'

    if 'status' in dados:
        status, erro = validar_status(dados['status'])
        if erro:
            return erro
        if status == 'sucata':
            marcar_sucata_manual(memoria)
        else:
            memoria.status = status
            if memoria.maquina_id and memoria.status in ('livre', 'sobrando'):
                from equipamentos.maquina.maquina_model import Maquina
                maquina = db.session.get(Maquina, memoria.maquina_id)
                if maquina and maquina.status == 'em_uso':
                    memoria.status = 'em_uso'

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Não foi possível atualizar a memória RAM.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao atualizar a memória RAM.'}, 500

    registrar_auditoria(
        acao = "atualizou",
        entidade = "memoria ram",
        entidade_id = memoria.id,
        descricao = f"Atualizou a memoria ram {memoria.quantidade}GB"
    )

    return {'mensagem': 'Memória RAM atualizada com sucesso', 'memoria_ram': memoria.to_dict()}, 200

@memoria_ram_bp.route('/<int:id>', methods=['DELETE'])
@apenas_ti
def deletar_memoria_ram(id):
    memoria = MemoriaRam.query.get_or_404(id)

    try:
        db.session.delete(memoria)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Não é possível deletar essa memória RAM.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao deletar a memória RAM.'}, 500

    registrar_auditoria(
        acao = "deletou",
        entidade = "memoria ram",
        entidade_id = memoria.id,
        descricao = f"Deletou a memória ram {memoria.quantidade}GB"
    )

    return {'mensagem': 'Memória RAM deletada com sucesso.'}, 200