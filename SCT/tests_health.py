from unittest.mock import patch

from django.db import DatabaseError
from django.test import TestCase
from django.urls import reverse


class HealthcheckTests(TestCase):
    def test_healthcheck_informa_estado_ok(self):
        respuesta = self.client.get(reverse('healthz'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), {'status': 'ok'})

    @patch('SCT.views.health.connection.cursor', side_effect=DatabaseError)
    def test_healthcheck_informa_base_no_disponible(self, _cursor):
        respuesta = self.client.get(reverse('healthz'))

        self.assertEqual(respuesta.status_code, 503)
        self.assertEqual(respuesta.json(), {'status': 'unavailable'})

    def test_healthcheck_solo_acepta_get(self):
        respuesta = self.client.post(reverse('healthz'))

        self.assertEqual(respuesta.status_code, 405)
