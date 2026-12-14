"""Select a release for the checked-out commit using the latest published tag."""

import re
import subprocess
import sys


RELEASE_INPUTS = ('ctgp_install', 'picker', ':(exclude)*.md', ':(exclude)picker/test_*')


def version(tag):
    number = r'(0|[1-9][0-9]*)'
    match = re.fullmatch(rf'v{number}\.{number}\.{number}', tag)
    if not match:
        raise ValueError(f'Expected a stable version such as v0.1.2, got {tag!r}')
    return tuple(map(int, match.groups()))


def git_output(*args):
    return subprocess.check_output(['git', *args], text=True).strip()


def git_predicate(*args):
    result = subprocess.run(['git', *args])
    if result.returncode not in (0, 1):
        result.check_returncode()
    return result.returncode == 0


def release_tag(latest, requested):
    major, minor, patch = version(latest)
    latest_ref = f'refs/tags/{latest}'
    if requested:
        requested_version = version(requested)
        if requested_version < (major, minor, patch):
            raise ValueError(f'{requested} precedes the published release {latest}')
    if not git_predicate('merge-base', '--is-ancestor', latest_ref, 'HEAD'):
        if not requested and git_predicate('merge-base', '--is-ancestor', 'HEAD', latest_ref):
            return ''  # A newer run already published this history.
        raise ValueError(f'The selected commit does not contain {latest}')
    if not requested and git_predicate('diff', '--quiet', latest_ref, 'HEAD', '--', *RELEASE_INPUTS):
        return ''

    tag = requested or f'v{major}.{minor}.{patch + 1}'
    if git_output('tag', '--list', tag):
        target = git_output('rev-parse', f'refs/tags/{tag}^{{commit}}')
        if target != git_output('rev-parse', 'HEAD'):
            raise ValueError(f'{tag} already belongs to a different commit')
    return '' if tag == latest else tag


if __name__ == '__main__':
    try:
        print(release_tag(*sys.argv[1:]))
    except ValueError as error:
        sys.exit(str(error))
