import logging

from bots.transcription_privacy import DEEPGRAM_PRIVACY_OPTIONS, transcription_policy


def transcribe_file(api_key, payload, options, base_url=None):
    if "deepgram" not in transcription_policy()["approved"]:
        raise ValueError("Deepgram denied by deployment policy")
    from deepgram import DeepgramClient, DeepgramClientOptions

    config = DeepgramClientOptions(verbose=logging.CRITICAL + 1, **({"url": base_url} if base_url else {}))
    client = DeepgramClient(api_key, config)
    return client.listen.rest.v("1").transcribe_file(payload, options, addons=DEEPGRAM_PRIVACY_OPTIONS.copy())
