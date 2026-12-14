from flask import Blueprint, request
from config import db
from perifericos.monitor.monitor_model import Monitor, validar_polegadas
from pessoas.auth.decorators import apenas_ti
from catalogos.marca.marca_model import Marca
from componentes.status_helper import marcar_sucata_periferico
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

monitor_bp = Blueprint('monitor_routes', __name__, url_prefix='/monitores')

STATUS_VALIDOS = {'livre', 'em_uso', 'sucata', 'sobrando'}

def validar_status(status):
    if not isinstance(status, str) or status.strip().lower() not in STATUS_VALIDOS:
        return None, ({'error': f'Status inválido. Use um de: {", ".join(sorted(STATUS_VALIDOS))}.'}, 400)
    return status.strip().lower(), None

def validar_marca_id(marca_id):
    if isinstance(marca_id, bool) or not isinstance(marca_id, int):
        return None, ({'error': 'A marca é obrigatória e deve ser o id (número inteiro) de uma marca.'}, 400)
    if not db.session.get(Marca, marca_id):
        return None, ({'error': 'Essa marca não existe ou não foi cadastrada.'}, 400)
    return marca_id, None

def _monitor_em_uso(monitor):
    from equipamentos.maquina.maquina_model import Maquina
    return Maquina.query.filter(
        (Maquina.monitor_id == monitor.id) | (Maquina.monitor_secundario_id == monitor.id)
    ).first()

@monitor_bp.route('/', methods=['POST'])
@apenas_ti
def adicionar_monitor():
    dados = request.get_json(silent=True) or {}

    polegadas, erro = validar_polegadas(dados.get('polegadas'), dados.get('marca_id'))
    if erro:
        return erro

    marca_id, erro = validar_marca_id(dados.get('marca_id'))
    if erro:
        return erro

    status, erro = validar_status(dados.get('status', 'livre'))
    if erro:
        return erro

    try:
        novo_monitor = Monitor(polegadas=polegadas, marca_id=marca_id, status=status)
        db.session.add(novo_monitor)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Não foi possível cadastrar o monitor. Verifique os dados informados.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao cadastrar o monitor.'}, 500

    return {'mensagem': 'Novo monitor cadastrado com sucesso', 'monitor': novo_monitor.to_dict()}, 201

@monitor_bp.route('/', methods=['GET'])
@apenas_ti
def listar_monitores():
    monitores = Monitor.query.all()
    return [monitor.to_dict() for monitor in monitores], 200

@monitor_bp.route('/<int:id>', methods=['GET'])
@apenas_ti
def obter_monitor(id):
    monitor = Monitor.query.get_or_404(id)
    return monitor.to_dict(), 200

@monitor_bp.route('/<int:id>', methods=['PATCH'])
@apenas_ti
def atualizar_monitor(id):
    monitor = Monitor.query.get_or_404(id)
    dados = request.get_json(silent=True) or {}

    if not any(campo in dados for campo in ('polegadas', 'marca_id', 'status')):
        return {'error': 'Nenhum campo para atualizar foi informado.'}, 400

    nova_marca_id = monitor.marca_id
    if 'marca_id' in dados:
        nova_marca_id, erro = validar_marca_id(dados['marca_id'])
        if erro:
            return erro

    novas_polegadas = monitor.polegadas
    if 'polegadas' in dados or 'marca_id' in dados:
        novas_polegadas, erro = validar_polegadas(
            dados.get('polegadas', monitor.polegadas), nova_marca_id, id_atual=monitor.id
        )
        if erro:
            return erro

    monitor.polegadas = novas_polegadas
    monitor.marca_id = nova_marca_id

    if 'status' in dados:
        status, erro = validar_status(dados['status'])
        if erro:
            return erro
        if status == 'sucata':
            maquina = _monitor_em_uso(monitor)
            if maquina:
                marcar_sucata_periferico(maquina, monitor)
            else:
                monitor.status = 'sucata'
        else:
            monitor.status = status

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao atualizar o monitor.'}, 500

    return {'mensagem': 'Monitor atualizado com sucesso', 'monitor': monitor.to_dict()}, 200

@monitor_bp.route('/<int:id>', methods=['DELETE'])
@apenas_ti
def deletar_monitor(id):
    monitor = Monitor.query.get_or_404(id)

    try:
        db.session.delete(monitor)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Não é possível deletar esse monitor, pois ele está vinculado a outros registros.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao deletar o monitor.'}, 500

    return {'mensagem': 'Monitor deletado com sucesso.'}, 200