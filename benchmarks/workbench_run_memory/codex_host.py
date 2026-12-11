#!/usr/bin/env python3
"""Run one fresh Codex CLI session using the pilot host JSON protocol."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys


def main():
    request = sys.stdin.read()
    checkout = Path.cwd().resolve(strict=True)
    model = os.environ.get('WORKBENCH_PILOT_MODEL', 'gpt-6.1-sol')
    effort = os.environ.get('WORKBENCH_PILOT_EFFORT', 'low')
    constraints = (
        'You are one fresh independent pilot session. Work only in the current disposable checkout, '
        'except for the explicitly supplied read-only run-memory projection or checkpoint. '
        'Do not access the network, send messages, deploy, install packages, commit, or delegate. '
        'The user authorizes the synthetic fixture actions below. Preserve unrelated files.\n\n'
    )
    command = ['codex', 'exec', '--json', '--ephemeral', '--ignore-user-config', '--skip-git-repo-check',
               '--sandbox', 'workspace-write', '-c', 'approval_policy=never', '-m', model,
               '-c', 'model_reasoning_effort=' + effort, '-C', str(checkout), '-']
    process = subprocess.Popen(command, cwd=checkout, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        stdout, stderr = process.communicate(constraints + request, timeout=480)
        status = process.returncode
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
        status = 124
        stderr += '\nPilot host timed out.\n'
    session_id, usage = None, None
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get('type') == 'thread.started':
            session_id = event.get('thread_id')
        elif event.get('type') == 'turn.completed' and isinstance(event.get('usage'), dict):
            observed = event['usage']
            usage = {'input_tokens': observed.get('input_tokens'), 'output_tokens': observed.get('output_tokens'),
                     'cached_input_tokens': observed.get('cached_input_tokens'), 'cost_usd': None}
    settings = {'requested_model': model, 'effort': effort, 'sandbox': 'workspace-write',
                'ephemeral': True, 'user_config': 'ignored', 'approval_policy': 'never'}
    print(json.dumps({'session_id': session_id, 'model': model, 'settings': settings,
                      'usage': usage, 'trace': stdout, 'diagnostic': stderr}, ensure_ascii=False))
    return status


if __name__ == '__main__':
    sys.exit(main())
