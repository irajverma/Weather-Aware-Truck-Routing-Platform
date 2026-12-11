"""Tests for common health endpoint and production settings."""

import importlib
import os
import sys
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import TestCase
from rest_framework.test import APIClient

import config.settings as project_settings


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

    def test_render_host_is_allowed_and_untrusted_host_is_rejected(self):
        allowed_resp = self.client.get(
            '/api/health/',
            HTTP_HOST='weather-aware-truck-routing-platform.onrender.com',
        )
        self.assertEqual(allowed_resp.status_code, 200)

        disallowed_resp = self.client.get(
            '/api/health/',
            HTTP_HOST='untrusted.example.com',
        )
        self.assertEqual(disallowed_resp.status_code, 400)


class ProductionSettingsTests(TestCase):
    def test_production_defaults_and_security_settings(self):
        self.assertFalse(settings.DEBUG)
        self.assertIn('weather-aware-truck-routing-platform.onrender.com', settings.ALLOWED_HOSTS)
        self.assertNotIn('*', settings.ALLOWED_HOSTS)
        self.assertEqual(settings.SECURE_PROXY_SSL_HEADER, ('HTTP_X_FORWARDED_PROTO', 'https'))
        self.assertTrue(settings.USE_X_FORWARDED_HOST)
        self.assertIn('http://localhost:5173', settings.CORS_ALLOWED_ORIGINS)
        self.assertIn('http://127.0.0.1:5173', settings.CORS_ALLOWED_ORIGINS)
        self.assertIn(
            'https://weather-aware-truck-routing-platform.onrender.com',
            settings.CSRF_TRUSTED_ORIGINS,
        )

    def test_env_overrides_merge_with_dev_origins_and_ignore_wildcards(self):
        env_patch = {
            'DJANGO_DEBUG': 'False',
            'DJANGO_SECRET_KEY': 'unit-test-production-secret-value',
            'DJANGO_ALLOWED_HOSTS': '*,api.example.com,weather-aware-truck-routing-platform.onrender.com',
            'CORS_ALLOWED_ORIGINS': 'https://truck-routing.vercel.app,*',
            'CSRF_TRUSTED_ORIGINS': 'https://truck-routing.vercel.app',
        }
        with patch.dict(os.environ, env_patch, clear=False):
            reloaded = importlib.reload(project_settings)
            try:
                self.assertFalse(reloaded.DEBUG)
                self.assertEqual(reloaded.SECRET_KEY, 'unit-test-production-secret-value')
                self.assertNotIn('*', reloaded.ALLOWED_HOSTS)
                self.assertIn('api.example.com', reloaded.ALLOWED_HOSTS)
                self.assertIn('https://truck-routing.vercel.app', reloaded.CORS_ALLOWED_ORIGINS)
                self.assertIn('http://localhost:5173', reloaded.CORS_ALLOWED_ORIGINS)
                self.assertIn('https://truck-routing.vercel.app', reloaded.CSRF_TRUSTED_ORIGINS)
            finally:
                importlib.reload(project_settings)

    def test_missing_secret_key_raises_in_production_non_test_mode(self):
        env_patch = {
            'DJANGO_DEBUG': 'False',
            'DJANGO_SECRET_KEY': '',
        }
        with (
            patch.dict(os.environ, env_patch, clear=False),
            patch.object(sys, 'argv', ['gunicorn', 'config.wsgi:application']),
        ):
            with self.assertRaises(ImproperlyConfigured):
                importlib.reload(project_settings)
        importlib.reload(project_settings)
