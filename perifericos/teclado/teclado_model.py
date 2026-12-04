from config import db

STATUS_TECLADO = ('livre', 'em_uso', 'sucata', 'sobrando')

class Teclado(db.Model):
    __tablename__ = 'teclados'

    id = db.Column(db.Integer, primary_key=True)
    tipo = db.Column(
        db.Enum('com_fio', 'bluetooth', name='tipo_Teclado'),
        nullable=False
    )
    status = db.Column(
        db.Enum(*STATUS_TECLADO, name='status_Teclado'),
        nullable=False,
        default='livre'
    )

    marca_id = db.Column(db.Integer, db.ForeignKey('marcas.id'), nullable=False)

    def __init__(self, tipo, marca_id, status='livre'):
        self.tipo = tipo
        self.marca_id = marca_id
        self.status = status

    def to_dict(self):
        from equipamentos.maquina.maquina_model import Maquina
        maquina_uso = Maquina.query.filter_by(teclado_id=self.id).first()

        return {
            'id': self.id,
            'tipo': self.tipo,
            'status': self.status,
            'marca': {'id': self.marca.id, 'nome': self.marca.nome} if self.marca else None,
            'maquina': {
                'id': maquina_uso.id,
                'nome': maquina_uso.nome,
                's_tag': maquina_uso.s_tag
            } if maquina_uso else None
        }
