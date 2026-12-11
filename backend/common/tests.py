"""Tests for common health endpoint."""

from django.test import TestCase
from rest_framework.test import APIClient


class HealthCheckTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_health_endpoint_returns_healthy(self):
        response = self.client.get('/api/health/')
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['status'], 'healthy')
        self.assertEqual(payload['services']['database'], 'ok')
        self.assertEqual(payload['services']['cache'], 'ok')
        self.assertEqual(payload['providers']['routing'], 'osrm')
        self.assertEqual(payload['providers']['weather'], 'open-meteo')
