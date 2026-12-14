from flask import Blueprint, request
from config import db
from perifericos.mouse.mouse_model import Mouse
from catalogos.marca.marca_model import Marca
from pessoas.auth.decorators import apenas_ti
from componentes.status_helper import marcar_sucata_periferico
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

mouse_bp = Blueprint('mouse_routes', __name__, url_prefix='/mouses')

STATUS_VALIDOS = {'livre', 'em_uso', 'sucata', 'sobrando'}
TIPOS_VALIDOS = {'com_fio', 'bluetooth'}

def validar_status(status):
    if not isinstance(status, str) or status.strip().lower() not in STATUS_VALIDOS:
        return None, ({'error': f'Status inválido. Use um de: {", ".join(sorted(STATUS_VALIDOS))}.'}, 400)
    return status.strip().lower(), None

def validar_tipo(tipo):
    if not isinstance(tipo, str):
        return None, ({'error': f'O tipo é obrigatório. Use um de: {", ".join(sorted(TIPOS_VALIDOS))}.'}, 400)
    tipo = tipo.strip().lower().replace(' ', '_')
    if tipo not in TIPOS_VALIDOS:
        return None, ({'error': f'Tipo inválido. Use um de: {", ".join(sorted(TIPOS_VALIDOS))}.'}, 400)
    return tipo, None

def validar_marca_id(marca_id):
    if isinstance(marca_id, bool) or not isinstance(marca_id, int):
        return None, ({'error': 'A marca é obrigatória e deve ser o id (número inteiro) de uma marca.'}, 400)
    if not db.session.get(Marca, marca_id):
        return None, ({'error': 'Essa marca não existe ou não foi cadastrada.'}, 400)
    return marca_id, None

def _mouse_em_uso(mouse):
    from equipamentos.maquina.maquina_model import Maquina
    return Maquina.query.filter_by(mouse_id=mouse.id).first()

@mouse_bp.route('/', methods=['POST'])
@apenas_ti
def adicionar_mouse():
    dados = request.get_json(silent=True) or {}

    tipo, erro = validar_tipo(dados.get('tipo'))
    if erro:
        return erro

    marca_id, erro = validar_marca_id(dados.get('marca_id'))
    if erro:
        return erro

    status, erro = validar_status(dados.get('status', 'livre'))
    if erro:
        return erro

    try:
        novo_mouse = Mouse(tipo=tipo, marca_id=marca_id, status=status)
        db.session.add(novo_mouse)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Não foi possível cadastrar o mouse. Verifique os dados informados.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao cadastrar o mouse.'}, 500

    return {'mensagem': 'Novo mouse cadastrado com sucesso', 'mouse': novo_mouse.to_dict()}, 201

@mouse_bp.route('/', methods=['GET'])
@apenas_ti
def listar_mouses():
    mouses = Mouse.query.all()
    return [mouse.to_dict() for mouse in mouses], 200

@mouse_bp.route('/<int:id>', methods=['GET'])
@apenas_ti
def obter_mouse(id):
    mouse = Mouse.query.get_or_404(id)
    return mouse.to_dict(), 200

@mouse_bp.route('/<int:id>', methods=['PATCH'])
@apenas_ti
def atualizar_mouse(id):
    mouse = Mouse.query.get_or_404(id)
    dados = request.get_json(silent=True) or {}

    if not any(campo in dados for campo in ('tipo', 'marca_id', 'status')):
        return {'error': 'Nenhum campo para atualizar foi informado.'}, 400

    if 'tipo' in dados:
        tipo, erro = validar_tipo(dados['tipo'])
        if erro:
            return erro
        mouse.tipo = tipo

    if 'marca_id' in dados:
        marca_id, erro = validar_marca_id(dados['marca_id'])
        if erro:
            return erro
        mouse.marca_id = marca_id

    if 'status' in dados:
        status, erro = validar_status(dados['status'])
        if erro:
            return erro
        if status == 'sucata':
            maquina = _mouse_em_uso(mouse)
            if maquina:
                marcar_sucata_periferico(maquina, mouse)
            else:
                mouse.status = 'sucata'
        else:
            mouse.status = status

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Não foi possível atualizar o mouse. Verifique os dados informados.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao atualizar o mouse.'}, 500

    return {'mensagem': 'Mouse atualizado com sucesso', 'mouse': mouse.to_dict()}, 200

@mouse_bp.route('/<int:id>', methods=['DELETE'])
@apenas_ti
def deletar_mouse(id):
    mouse = Mouse.query.get_or_404(id)

    try:
        db.session.delete(mouse)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Não é possível deletar esse mouse, pois ele está vinculado a outros registros.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao deletar o mouse.'}, 500

    return {'mensagem': 'Mouse deletado com sucesso.'}, 200