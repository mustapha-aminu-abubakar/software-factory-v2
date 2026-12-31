#!/usr/bin/env bash

ensure_controller_prerequisites() {
  local os_release_file="${1:-/etc/os-release}"
  local apt_get="${2:-apt-get}"
  local missing=()
  local uid

  if ! command -v python3 >/dev/null 2>&1; then
    missing+=(python3 python3-yaml)
  elif ! python3 -c 'import yaml' >/dev/null 2>&1; then
    missing+=(python3-yaml)
  fi
  if ! command -v ansible-playbook >/dev/null 2>&1; then
    missing+=(ansible-core)
  fi

  if ((${#missing[@]} == 0)); then
    return 0
  fi

  if [[ ! -r "$os_release_file" ]]; then
    printf 'Cannot install missing controller prerequisites: OS release information is unavailable.\n' >&2
    return 1
  fi
  local ID="" VERSION_ID=""
  # shellcheck disable=SC1090
  source "$os_release_file"
  if [[ "$ID" != ubuntu || "$VERSION_ID" != 24.04 ]]; then
    printf 'Cannot install missing controller prerequisites: automatic installation supports Ubuntu 24.04 only.\n' >&2
    return 1
  fi
  if ! command -v "$apt_get" >/dev/null 2>&1; then
    printf 'Cannot install missing controller prerequisites: apt-get is unavailable.\n' >&2
    return 1
  fi

  uid=$(id -u) || {
    printf 'Cannot install missing controller prerequisites: could not determine the current UID.\n' >&2
    return 1
  }
  local privilege=()
  if [[ "$uid" != 0 ]]; then
    if ! command -v sudo >/dev/null 2>&1 || ! sudo -n true >/dev/null 2>&1; then
      printf 'Cannot install missing controller prerequisites: run as root or configure noninteractive sudo.\n' >&2
      return 1
    fi
    privilege=(sudo -n)
  fi

  printf 'Installing missing controller packages: %s\n' "${missing[*]}"
  "${privilege[@]}" "$apt_get" update || {
    printf 'apt-get update failed; controller prerequisites were not installed.\n' >&2
    return 1
  }
  "${privilege[@]}" "$apt_get" install -y --no-install-recommends "${missing[@]}" || {
    printf 'apt-get install failed; review the package manager result and retry.\n' >&2
    return 1
  }

  if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import yaml' >/dev/null 2>&1 || ! command -v ansible-playbook >/dev/null 2>&1; then
    printf 'Controller package installation completed, but required commands are still unavailable.\n' >&2
    return 1
  fi
}
