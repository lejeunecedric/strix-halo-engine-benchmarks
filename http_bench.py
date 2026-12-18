#!/usr/bin/env python3
"""Run the same prompt against an OpenAI-compatible streaming server and record metrics."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent


def summarize(response: dict, started: float, first_token: float | None, wall: float) -> dict:
    usage = response.get('usage') or {}
    prompt_tokens = int(usage.get('prompt_tokens') or 0)
    completion_tokens = int(usage.get('completion_tokens') or 0)
    ttft = first_token - started if first_token is not None else None
    decode_seconds = wall - ttft if ttft is not None else None
    return {
        'prompt_tokens': prompt_tokens,
        'completion_tokens': completion_tokens,
        'cached_tokens': (usage.get('prompt_tokens_details') or {}).get('cached_tokens', 0),
        'ttft_seconds': round(ttft, 3) if ttft is not None else None,
        'wall_seconds': round(wall, 3),
        'prefill_tok_s': round(prompt_tokens / ttft, 2) if ttft and prompt_tokens else None,
        'decode_tok_s': round(completion_tokens / decode_seconds, 2) if decode_seconds and decode_seconds > 0 and completion_tokens else None,
        'finish_reason': (response.get('choices') or [{}])[0].get('finish_reason'),
        'text_sha256': hashlib.sha256((response.get('text') or '').encode()).hexdigest(),
        'text_head': (response.get('text') or '')[:300],
        'text_tail': (response.get('text') or '')[-500:],
        'raw_response': response,
    }


def request(base: str, model: str, prompt: str, output: str, max_tokens: int, timeout: int, output_dir: Path,
            reasoning_effort: str = 'none', drafter: str | None = None) -> dict:
    body = {
        'model': model,
        'messages': [{'role': 'user', 'content': prompt}],
        'temperature': 0,
        'max_tokens': max_tokens,
        'stream': True,
        'stream_options': {'include_usage': True},
        # Halogen rejects a top-level reasoning_effort combined with
        # enable_thinking=false. Keep the controls consistent for every engine.
        'reasoning_effort': reasoning_effort,
    }
    if reasoning_effort not in ('none', 'off', 'false'):
        body['chat_template_kwargs'] = {'enable_thinking': True, 'preserve_thinking': True}
    else:
        body['chat_template_kwargs'] = {'enable_thinking': False, 'preserve_thinking': True}
    if drafter is not None:
        body['drafter'] = drafter
    req = urllib.request.Request(
        base.rstrip('/') + '/v1/chat/completions',
        data=json.dumps(body).encode(),
        headers={'Content-Type': 'application/json'}, method='POST')
    started = time.time()
    first_token = None
    text = ''
    reasoning = ''
    usage = {}
    finish_reason = None
    raw_events = []
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            deadline = started + timeout
            for raw in response:
                if time.time() >= deadline:
                    raise TimeoutError(f'Overall request deadline exceeded: {timeout} seconds')
                line = raw.decode('utf-8', 'replace').strip()
                if not line.startswith('data:'):
                    continue
                data = line[5:].strip()
                if data == '[DONE]':
                    break
                try:
                    event = json.loads(data)
                except json.JSONDecodeError:
                    continue
                raw_events.append(event)
                choices = event.get('choices') or []
                if choices:
                    delta = choices[0].get('delta') or {}
                    content = delta.get('content') or ''
                    reasoning_delta = delta.get('reasoning_content') or ''
                    if reasoning_delta:
                        if first_token is None:
                            first_token = time.time()
                        reasoning += reasoning_delta
                    if content and first_token is None:
                        first_token = time.time()
                    text += content
                    finish_reason = choices[0].get('finish_reason') or finish_reason
                if event.get('usage'):
                    usage = event['usage']
        wall = time.time() - started
        completed_events = [event for event in raw_events if event.get('choices') and event['choices'][0].get('finish_reason')]
        response_data = {
            'text': text,
            'reasoning': reasoning,
            'usage': usage,
            'choices': [{'finish_reason': finish_reason}],
            'events': raw_events,
        }
        result = summarize(response_data, started, first_token, wall)
        result['requested_reasoning_effort'] = reasoning_effort
        result['requested_drafter'] = drafter
        result['reasoning_sha256'] = hashlib.sha256(reasoning.encode()).hexdigest()
        result['reasoning_head'] = reasoning[:300]
        result['reasoning_tail'] = reasoning[-500:]
        result['reasoning_characters'] = len(reasoning)
        result['http_error'] = None
        # A clean HTTP 200 does not imply a complete generation. llama-server can
        # close the stream during a backend failure; require explicit finish/usage.
        if not completed_events or not usage or not finish_reason:
            tail = raw_events[-3:] if raw_events else []
            result['http_error'] = 'Incomplete SSE stream: missing finish_reason or usage; last events=' + json.dumps(tail)[:1500]
            result['prompt_tokens'] = None
            result['completion_tokens'] = None
            result['prefill_tok_s'] = None
            result['decode_tok_s'] = None
    except urllib.error.HTTPError as exc:
        wall = time.time() - started
        result = {
            'http_error': f'HTTP {exc.code}: {exc.read()[:1000]!r}',
            'wall_seconds': round(wall, 3),
            'prompt_tokens': None,
            'completion_tokens': None,
        }
    except Exception as exc:
        wall = time.time() - started
        result = {
            'http_error': repr(exc),
            'wall_seconds': round(wall, 3),
            'prompt_tokens': None,
            'completion_tokens': None,
        }
    output_path = output_dir / output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('raw_response', 'events')}, indent=2), flush=True)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True)
    parser.add_argument('--model', required=True)
    parser.add_argument('--prompt', default=str(ROOT / 'campaign' / 'prompt_rsa_128k.txt'))
    parser.add_argument('--out', required=True)
    parser.add_argument('--max-tokens', type=int, default=2048)
    parser.add_argument('--timeout', type=int, default=1800)
    parser.add_argument('--reasoning-effort', default='none', help='Chat-template reasoning effort; use medium for this campaign')
    parser.add_argument('--drafter', choices=['auto', 'mtp', 'dflash2', 'off', 'serial'], default=None,
                        help='Speculative decoder override: Loom MTP or Halogen mtp/serial')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'campaign' / 'runs')
    args = parser.parse_args()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    prompt = Path(args.prompt).read_text()
    result = request(args.base, args.model, prompt, args.out, args.max_tokens, args.timeout, output_dir,
                     reasoning_effort=args.reasoning_effort, drafter=args.drafter)
    expected = 131072
    # Chat templates add control tokens; report the exact server count.
    if result.get('prompt_tokens') is not None and not 131000 <= result['prompt_tokens'] <= 133000:
        print(f'WARNING: unexpected prompt token count {result["prompt_tokens"]}; expected about {expected}', flush=True)
        return 2
    return 1 if result.get('http_error') else 0


if __name__ == '__main__':
    raise SystemExit(main())
