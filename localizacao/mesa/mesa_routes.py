from flask import Blueprint, request
from config import db
from localizacao.mesa.mesa_model import Mesa, validar_nome
from pessoas.auth.decorators import apenas_ti
from localizacao.andar.andar_model import Andar
from equipamentos.maquina.maquina_model import Maquina
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

mesa_bp = Blueprint('mesa_routes', __name__, url_prefix='/mesas')

STATUS_VALIDOS = {'livre', 'ocupada', 'sucata', 'inativa', 'refeitorio'}

def validar_status(status):
    if not isinstance(status, str) or status.strip().lower() not in STATUS_VALIDOS:
        return None, ({'error': f'Status inválido. Use um de: {", ".join(sorted(STATUS_VALIDOS))}.'}, 400)
    return status.strip().lower(), None

def validar_andar_id(andar_id):
    if isinstance(andar_id, str) and andar_id.strip().isdigit():
        andar_id = int(andar_id.strip())
    if isinstance(andar_id, bool) or not isinstance(andar_id, int):
        return None, ({'error': 'O andar é obrigatório e deve ser o id (número inteiro) de um andar.'}, 400)
    if not db.session.get(Andar, andar_id):
        return None, ({'error': 'Esse andar não existe ou não foi cadastrado.'}, 400)
    return andar_id, None

def validar_maquina_id(maquina_id):
    if maquina_id in (None, "", 0):
        return None, None
    if isinstance(maquina_id, str) and maquina_id.strip().isdigit():
        maquina_id = int(maquina_id.strip())
    if isinstance(maquina_id, bool) or not isinstance(maquina_id, int):
        return None, ({'error': 'A máquina deve ser o id (número inteiro) de uma máquina ou vazio.'}, 400)
    if not db.session.get(Maquina, maquina_id):
        return None, ({'error': 'Essa máquina não existe ou não foi cadastrada.'}, 400)
    return maquina_id, None

@mesa_bp.route('/', methods=['POST'])
@apenas_ti
def adicionar_mesa():
    dados = request.get_json(silent=True) or {}

    andar_id, erro = validar_andar_id(dados.get('andar_id'))
    if erro:
        return erro

    nome, erro = validar_nome(dados.get('nome'), andar_id)
    if erro:
        return erro

    maquina_id, erro = validar_maquina_id(dados.get('maquina_id'))
    if erro:
        return erro

    status, erro = validar_status(dados.get('status', 'livre'))
    if erro:
        return erro

    try:
        nova_mesa = Mesa(nome=nome, andar_id=andar_id, maquina_id=maquina_id, status=status)
        db.session.add(nova_mesa)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Já existe uma mesa com esse nome neste andar.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao cadastrar a mesa.'}, 500

    return {'mensagem': 'Nova mesa cadastrada com sucesso', 'mesa': nova_mesa.to_dict()}, 201

@mesa_bp.route('/', methods=['GET'])
@apenas_ti
def listar_mesas():
    mesas = Mesa.query.all()
    return [mesa.to_dict() for mesa in mesas], 200

@mesa_bp.route('/<int:id>', methods=['GET'])
@apenas_ti
def obter_mesa(id):
    mesa = Mesa.query.get_or_404(id)
    return mesa.to_dict(), 200

@mesa_bp.route('/<int:id>', methods=['PATCH'])
@apenas_ti
def atualizar_mesa(id):
    mesa = Mesa.query.get_or_404(id)
    dados = request.get_json(silent=True) or {}

    if not any(campo in dados for campo in ('nome', 'andar_id', 'status', 'maquina_id')):
        return {'error': 'Nenhum campo para atualizar foi informado.'}, 400

    novo_andar_id = mesa.andar_id
    if 'andar_id' in dados:
        novo_andar_id, erro = validar_andar_id(dados['andar_id'])
        if erro:
            return erro

    if 'nome' in dados or 'andar_id' in dados:
        nome, erro = validar_nome(
            dados.get('nome', mesa.nome),
            novo_andar_id,
            id_atual=mesa.id,
        )
        if erro:
            return erro
        mesa.nome = nome
        mesa.andar_id = novo_andar_id

    if 'maquina_id' in dados:
        maquina_id, erro = validar_maquina_id(dados['maquina_id'])
        if erro:
            return erro
        mesa.maquina_id = maquina_id

    if 'status' in dados:
        status, erro = validar_status(dados['status'])
        if erro:
            return erro
        mesa.status = status

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Já existe uma mesa com esse nome neste andar.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao atualizar a mesa.'}, 500

    return {'mensagem': 'Mesa atualizada com sucesso', 'mesa': mesa.to_dict()}, 200

@mesa_bp.route('/<int:id>', methods=['DELETE'])
@apenas_ti
def deletar_mesa(id):
    mesa = Mesa.query.get_or_404(id)

    try:
        db.session.delete(mesa)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Não é possível deletar essa mesa, pois ela está vinculada a outros registros.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao deletar a mesa.'}, 500

    return {'mensagem': 'Mesa deletada com sucesso.'}, 200