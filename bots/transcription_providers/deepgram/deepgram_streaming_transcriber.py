import logging
import time

from deepgram import (
    DeepgramClient,
    DeepgramClientOptions,
    LiveOptions,
    LiveTranscriptionEvents,
)

from bots.transcription_privacy import DEEPGRAM_PRIVACY_OPTIONS, approved_deepgram_callback, transcription_policy

logger = logging.getLogger(__name__)


class DeepgramStreamingTranscriber:
    def __init__(self, *, deepgram_api_key, interim_results, language, model, sample_rate, callback, redaction_settings=None, replace_settings=None):
        if "deepgram" not in transcription_policy()["approved"]:
            raise ValueError("Deepgram denied by deployment policy")
        if not approved_deepgram_callback(callback):
            raise ValueError("Deepgram callback denied by deployment policy")
        # Disable the SDK logger, which can print query parameters and payloads.
        config = DeepgramClientOptions(verbose=logging.CRITICAL + 1, options={"keepalive": "true"})

        self.last_send_time = time.time()

        # Create a websocket connection using the DEEPGRAM_API_KEY from environment variables
        self.deepgram = DeepgramClient(deepgram_api_key, config)

        # Use the listen.live class to create the websocket connection
        self.dg_connection = self.deepgram.listen.websocket.v("1")

        def on_error(self, error, **kwargs):
            logger.warning("Deepgram streaming transcription failed")

        self.dg_connection.on(LiveTranscriptionEvents.Error, on_error)

        options = LiveOptions(
            model=model,
            smart_format=True,
            language=language,
            encoding="linear16",
            sample_rate=sample_rate,
            interim_results=interim_results,
            callback=callback,
            redact=redaction_settings,
            replace=replace_settings,
        )
        if not self.dg_connection.start(options, addons=DEEPGRAM_PRIVACY_OPTIONS.copy()):
            raise RuntimeError("Deepgram stream could not start")

    def send(self, data):
        self.dg_connection.send(data)
        self.last_send_time = time.time()

    def finish(self):
        self.dg_connection.finish()
