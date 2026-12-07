"""Una actividad derivada de un beneficio no resta cupo diario (RN-20).

``actividades.cupos.admitir`` recalcula lo usado cuando la fila del día todavía
no existe. Ese recálculo contaba también las actividades derivadas de un
beneficio, así que la primera entrega del día descontaba cupo de un proceso que
es independiente.
"""

from django.utils.timezone import localdate

from actividades.cupos import admitir
from actividades.models import Actividad
from indicadores.models import Item

from .base import BaseBeneficios


class BeneficioNoConsumeCupoDiarioTests(BaseBeneficios):
    def setUp(self):
        super().setUp()
        self.item = Item.objects.create(
            nombre='Ítem demo', cargo=self.cargo, delegacion=self.delegacion)
        Actividad.objects.create(
            funcionario=self.funcionario, item=self.item, fecha=localdate(),
            descripcion='Beneficio entregado', origen=Actividad.Origen.BENEFICIO)

    def test_siete_registros_pese_a_una_actividad_derivada(self):
        admitidos = 0
        for _ in range(7):
            with admitir(self.funcionario.pk):
                admitidos += 1
        self.assertEqual(admitidos, 7)
