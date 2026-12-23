from flask import Blueprint, request
from config import db
from componentes.processador.processador_model import Processador, validar_modelo
from pessoas.auth.decorators import apenas_ti
from catalogos.marca.marca_model import Marca
from componentes.status_helper import marcar_sucata_manual
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from auditoria.auditoria_helper import registrar_auditoria

processador_bp = Blueprint('processador_routes', __name__, url_prefix='/processadores')

STATUS_VALIDOS = {'livre', 'em_uso', 'sucata', 'sobrando'}

def validar_status(status):
    if not isinstance(status, str):
        return None, ({'error': f'Status inválido. Use um de: {", ".join(sorted(STATUS_VALIDOS))}.'}, 400)
    status = status.strip().lower().replace(' ', '_')
    if status not in STATUS_VALIDOS:
        return None, ({'error': f'Status inválido. Use um de: {", ".join(sorted(STATUS_VALIDOS))}.'}, 400)
    return status, None

def validar_marca_id(marca_id):
    if isinstance(marca_id, bool) or not isinstance(marca_id, int):
        return None, ({'error': 'A marca é obrigatória e deve ser o id (número inteiro) de uma marca.'}, 400)
    if not db.session.get(Marca, marca_id):
        return None, ({'error': 'Essa marca não existe ou não foi cadastrada.'}, 400)
    return marca_id, None

@processador_bp.route('/', methods=['POST'])
@apenas_ti
def adicionar_processador():
    dados = request.get_json(silent=True) or {}

    modelo, erro = validar_modelo(dados.get('modelo'))
    if erro:
        return erro

    marca_id, erro = validar_marca_id(dados.get('marca_id'))
    if erro:
        return erro

    status, erro = validar_status(dados.get('status', 'livre'))
    if erro:
        return erro

    try:
        novo_processador = Processador(modelo=modelo, marca_id=marca_id, status=status)
        db.session.add(novo_processador)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Não foi possível cadastrar o processador. Verifique os dados informados.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao cadastrar o processador.'}, 500

    registrar_auditoria(
        acao = "criou",
        entidade = "processador",
        entidade_id = novo_processador.id,
        descricao = f"Adicionou um novo processador {novo_processador.modelo}"
    )

    return {'mensagem': 'Novo processador cadastrado com sucesso', 'processador': novo_processador.to_dict()}, 201

@processador_bp.route('/', methods=['GET'])
@apenas_ti
def listar_processadores():
    processadores = Processador.query.all()
    return [p.to_dict() for p in processadores], 200

@processador_bp.route('/<int:id>', methods=['GET'])
@apenas_ti
def obter_processador(id):
    processador = Processador.query.get_or_404(id)
    return processador.to_dict(), 200

@processador_bp.route('/<int:id>', methods=['PATCH'])
@apenas_ti
def atualizar_processador(id):
    processador = Processador.query.get_or_404(id)
    dados = request.get_json(silent=True) or {}

    if not any(campo in dados for campo in ('modelo', 'marca_id', 'status')):
        return {'error': 'Nenhum campo para atualizar foi informado.'}, 400

    if 'modelo' in dados:
        modelo, erro = validar_modelo(dados['modelo'])
        if erro:
            return erro
        processador.modelo = modelo

    if 'marca_id' in dados:
        marca_id, erro = validar_marca_id(dados['marca_id'])
        if erro:
            return erro
        processador.marca_id = marca_id

    if 'status' in dados:
        status, erro = validar_status(dados['status'])
        if erro:
            return erro
        if status == 'sucata':
            marcar_sucata_manual(processador)
        else:
            processador.status = status
            if processador.maquina_id and processador.status in ('livre', 'sobrando'):
                from equipamentos.maquina.maquina_model import Maquina
                maquina = db.session.get(Maquina, processador.maquina_id)
                if maquina and maquina.status == 'em_uso':
                    processador.status = 'em_uso'

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Não foi possível atualizar o processador. Verifique os dados informados.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao atualizar o processador.'}, 500

    registrar_auditoria (
        acao = "atualizou",
        entidade = "processador",
        entidade_id = processador.id,
        descricao = f"Atualizou o processador {processador.modelo}"
    )

    return {'mensagem': 'Processador atualizado com sucesso', 'processador': processador.to_dict()}, 200

@processador_bp.route('/<int:id>', methods=['DELETE'])
@apenas_ti
def deletar_processador(id):
    processador = Processador.query.get_or_404(id)

    try:
        db.session.delete(processador)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Não é possível deletar esse processador, pois ele está vinculado a outros registros.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao deletar o processador.'}, 500

    registrar_auditoria(
        acao = "deletou",
        entidade = "processador",
        entidade_id = processador.id,
        descricao = f"Deletou o processador {processador.modelo}"
    )

    return {'mensagem': 'Processador deletado com sucesso.'}, 200