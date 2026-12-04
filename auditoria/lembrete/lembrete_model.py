from datetime import datetime
from config import db

class Lembrete(db.Model):
    __tablename__ = 'lembretes'

    id = db.Column(db.Integer, primary_key=True)
    texto = db.Column(db.String(500), nullable=False)
    concluido = db.Column(db.Boolean, nullable=False, default=False)
    criado_por_id = db.Column(db.Integer, db.ForeignKey('equipe_ti.id'), nullable=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    criado_por = db.relationship('EquipeTI')

    def __init__(self, texto, concluido=False, criado_por_id=None):
        self.texto = texto
        self.concluido = concluido
        self.criado_por_id = criado_por_id

    def to_dict(self):
        return {
            'id': self.id,
            'texto': self.texto,
            'concluido': self.concluido,
            'criado_por_id': self.criado_por_id,
            'criado_por': {
                'id': self.criado_por.id,
                'nome': self.criado_por.nome or self.criado_por.email,
            } if self.criado_por else None,
            'criado_em': self.criado_em.isoformat() if self.criado_em else None,
        }

def validar_texto(texto):
    if not isinstance(texto, str) or not texto.strip():
        return None, ({'error': 'O texto do lembrete é obrigatório.'}, 400)
    texto = texto.strip()
    if len(texto) > 500:
        return None, ({'error': 'O lembrete deve ter no máximo 500 caracteres.'}, 400)
    return texto, None