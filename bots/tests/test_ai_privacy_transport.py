"""Test the installed SDK's serialized requests with no outbound provider calls."""
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import httpx
from deepgram import DeepgramApiError, PrerecordedOptions

from bots.transcription_privacy import approved_deepgram_callback, transcription_policy
from bots.transcription_providers.deepgram.deepgram_streaming_transcriber import DeepgramStreamingTranscriber
from bots.transcription_providers.deepgram.prerecorded import transcribe_file


class AIPrivacyTransportTests(unittest.TestCase):
    def assert_privacy_query(self, url):
        query = parse_qs(urlsplit(str(url)).query)
        self.assertEqual(query["mip_opt_out"], ["true"])
        self.assertEqual(query["redact_usage"], ["true"])
        self.assertFalse({"tag", "extra"} & query.keys())
        return query

    def test_prerecorded_http_query_serialized_by_deepgram_sdk(self):
        def transport(request):
            self.assertEqual(request.method, "POST")
            self.assertEqual(request.url.path, "/v1/listen")
            self.assertEqual(self.assert_privacy_query(request.url)["keyterm"], ["synthetic-customer"])
            self.assertEqual(request.content, b"synthetic-audio")
            return httpx.Response(400, json={"err_code": "test", "err_msg": "synthetic"})

        client = httpx.Client(transport=httpx.MockTransport(transport))
        with patch("deepgram.clients.common.v1.abstract_sync_rest.httpx.Client", return_value=client):
            with self.assertRaises(DeepgramApiError):
                transcribe_file("synthetic", {"buffer": b"synthetic-audio"}, PrerecordedOptions(model="nova-3", keyterm=["synthetic-customer"]))

    def test_websocket_handshake_query_serialized_by_deepgram_sdk(self):
        callback = "https://callbacks.example.invalid/deepgram"
        with patch.dict(os.environ, {"DEEPGRAM_TRANSCRIPT_CALLBACK_URL": callback}), patch(
            "deepgram.clients.common.v1.abstract_sync_websocket.connect", side_effect=RuntimeError("transport intercepted")
        ) as connect:
            with self.assertRaisesRegex(RuntimeError, "Deepgram stream could not start"):
                DeepgramStreamingTranscriber(
                    deepgram_api_key="synthetic", interim_results=True, language="multi",
                    model="nova-3", sample_rate=16000, callback=callback,
                )
        connect.assert_called_once()
        url = connect.call_args.args[0]
        self.assertEqual(urlsplit(url).path, "/v1/listen")
        self.assertEqual(self.assert_privacy_query(url)["callback"], [callback])

    def test_customer_controlled_callback_rejected_before_connection(self):
        callback = "https://callbacks.example.invalid/deepgram?secret=synthetic"
        with patch.dict(os.environ, {"DEEPGRAM_TRANSCRIPT_CALLBACK_URL": callback}), patch(
            "deepgram.clients.common.v1.abstract_sync_websocket.connect"
        ) as connect:
            self.assertFalse(approved_deepgram_callback(callback))
            with self.assertRaisesRegex(ValueError, "callback denied"):
                DeepgramStreamingTranscriber(
                    deepgram_api_key="synthetic", interim_results=True, language="multi",
                    model="nova-3", sample_rate=16000, callback=callback,
                )
        connect.assert_not_called()

    def test_restricted_policy_denies_missing_and_invalid_config(self):
        with patch.dict(os.environ, {"AI_PROVIDER_POLICY_MODE": "restricted"}, clear=True):
            self.assertEqual(transcription_policy()["approved"], [])
            os.environ["AI_APPROVED_PROVIDERS"] = "deepgram,typo"
            self.assertEqual(transcription_policy()["approved"], [])
            os.environ["AI_APPROVED_PROVIDERS"] = "attendee,gemini,platform_captions"
            self.assertEqual(transcription_policy()["approved"], ["platform_captions"])

    def test_direct_deepgram_transports_block_unapproved_audio(self):
        with patch.dict(os.environ, {"AI_PROVIDER_POLICY_MODE": "restricted", "AI_APPROVED_PROVIDERS": "platform_captions"}), patch(
            "deepgram.clients.common.v1.abstract_sync_websocket.connect"
        ) as connect, patch("deepgram.clients.common.v1.abstract_sync_rest.httpx.Client") as client:
            with self.assertRaisesRegex(ValueError, "Deepgram denied"):
                transcribe_file("synthetic", {"buffer": b"customer-audio"}, PrerecordedOptions(model="nova-3"))
            with self.assertRaisesRegex(ValueError, "Deepgram denied"):
                DeepgramStreamingTranscriber(
                    deepgram_api_key="synthetic", interim_results=True, language="multi",
                    model="nova-3", sample_rate=16000, callback=None,
                )
        connect.assert_not_called()
        client.assert_not_called()
