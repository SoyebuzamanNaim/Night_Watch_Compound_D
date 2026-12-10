"""Bounded stateless REST adapters. No automatic retries, tools or stored conversations."""
import httpx

from app.compiler.schema import API_REVISION, TRANSPORT_SCHEMA
from app.compiler.validation import InvalidArtifact, strict_json

GEMINI_URL = 'https://generativelanguage.googleapis.com/v1beta/interactions'
GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions'


class ProviderFailure(Exception):
    def __init__(self, category, status=None):
        self.category = category
        self.status = status
        super().__init__(category)


def gemini_text(data):
    if type(data) is not dict or data.get('status') != 'completed':
        raise ProviderFailure('incomplete_response')
    steps = data.get('steps')
    if type(steps) is not list:
        raise ProviderFailure('invalid_response_envelope')
    texts = []
    for step in steps:
        if type(step) is not dict:
            raise ProviderFailure('invalid_response_envelope')
        if step.get('type') != 'model_output':
            continue
        content = step.get('content')
        if type(content) is not list:
            raise ProviderFailure('invalid_response_envelope')
        for part in content:
            if type(part) is not dict:
                raise ProviderFailure('invalid_response_envelope')
            if part.get('type') == 'text':
                if type(part.get('text')) is not str:
                    raise ProviderFailure('invalid_response_envelope')
                texts.append(part['text'])
    if not texts or not ''.join(texts):
        raise ProviderFailure('empty_response')
    return ''.join(texts)


def groq_text(data):
    try:
        choice = data['choices'][0]
        text = choice['message']['content']
        if choice['finish_reason'] != 'stop' or type(text) is not str or not text:
            raise ProviderFailure('incomplete_response')
        return text
    except (KeyError, IndexError, TypeError):
        raise ProviderFailure('invalid_response_envelope') from None


async def request_provider(provider, settings, client, instructions, raw, timeout):
    from app.db import canonical
    if provider == 'gemini':
        if not settings.gemini_api_key:
            raise ProviderFailure('missing_credential')
        url = GEMINI_URL
        headers = {'x-goog-api-key': settings.gemini_api_key, 'Api-Revision': API_REVISION}
        payload = {'model': settings.gemini_model, 'system_instruction': instructions,
                   'input': canonical(raw), 'store': False,
                   'response_format': {'type': 'text', 'mime_type': 'application/json', 'schema': TRANSPORT_SCHEMA}}
        thinking = getattr(settings, 'gemini_thinking_level', None)
        if thinking is not None:
            if thinking not in {'minimal', 'low', 'medium', 'high'}:
                raise ProviderFailure('invalid_thinking_configuration')
            payload['generation_config'] = {'thinking_level': thinking}
        extractor = gemini_text
    else:
        if not settings.groq_api_key:
            raise ProviderFailure('missing_credential')
        url = GROQ_URL
        headers = {'Authorization': 'Bearer ' + settings.groq_api_key}
        payload = {'model': settings.groq_model, 'messages': [{'role': 'system', 'content': instructions},
                   {'role': 'user', 'content': canonical(raw)}], 'stream': False,
                   'reasoning_effort': 'low', 'include_reasoning': False,
                   'response_format': {'type': 'json_schema', 'json_schema': {
                       'name': 'night_watch_rules', 'strict': True, 'schema': TRANSPORT_SCHEMA}}}
        extractor = groq_text
    try:
        response = await client.post(url, headers=headers, json=payload, timeout=httpx.Timeout(timeout))
        if response.status_code != 200:
            raise ProviderFailure('http_error', response.status_code)
        envelope = strict_json(response.content)
        if type(envelope) is not dict:
            raise ProviderFailure('invalid_response_envelope')
        return strict_json(extractor(envelope))
    except httpx.TimeoutException:
        raise ProviderFailure('timeout') from None
    except httpx.TransportError:
        raise ProviderFailure('network_error') from None
    except (ValueError, TypeError, KeyError, InvalidArtifact):
        raise ProviderFailure('invalid_json_or_envelope') from None
