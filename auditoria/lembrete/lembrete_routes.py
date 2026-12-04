from flask import Blueprint, request, g
from config import db
from auditoria.lembrete.lembrete_model import Lembrete, validar_texto
from pessoas.auth.decorators import apenas_ti
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

lembrete_bp = Blueprint('lembrete_routes', __name__, url_prefix='/lembretes')


@lembrete_bp.route('/', methods=['GET'])
@apenas_ti
def listar_lembretes():
    lembretes = Lembrete.query.order_by(
        Lembrete.concluido.asc(),
        Lembrete.criado_em.desc(),
    ).all()
    return [l.to_dict() for l in lembretes], 200


@lembrete_bp.route('/', methods=['POST'])
@apenas_ti
def adicionar_lembrete():
    dados = request.get_json(silent=True) or {}

    texto, erro = validar_texto(dados.get('texto'))
    if erro:
        return erro

    membro_id = getattr(g, 'membro', None).id if hasattr(g, 'membro') and g.membro else None

    try:
        novo = Lembrete(
            texto=texto,
            concluido=bool(dados.get('concluido', False)),
            criado_por_id=membro_id,
        )
        db.session.add(novo)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Não foi possível criar o lembrete.'}, 409
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao criar o lembrete.'}, 500

    return {'mensagem': 'Lembrete criado', 'lembrete': novo.to_dict()}, 201


@lembrete_bp.route('/<int:id>', methods=['PATCH'])
@apenas_ti
def atualizar_lembrete(id):
    lembrete = db.get_or_404(Lembrete, id)
    dados = request.get_json(silent=True) or {}

    if not any(c in dados for c in ('texto', 'concluido')):
        return {'error': 'Nenhum campo para atualizar.'}, 400

    if 'texto' in dados:
        texto, erro = validar_texto(dados['texto'])
        if erro:
            return erro
        lembrete.texto = texto

    if 'concluido' in dados:
        lembrete.concluido = bool(dados['concluido'])

    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao atualizar.'}, 500

    return {'mensagem': 'Lembrete atualizado', 'lembrete': lembrete.to_dict()}, 200


@lembrete_bp.route('/<int:id>', methods=['DELETE'])
@apenas_ti
def deletar_lembrete(id):
    lembrete = db.get_or_404(Lembrete, id)
    try:
        db.session.delete(lembrete)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return {'error': 'Erro ao deletar.'}, 500
    return {'mensagem': 'Lembrete deletado'}, 200