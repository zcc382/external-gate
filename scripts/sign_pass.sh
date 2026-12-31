#!/usr/bin/env bash
# Sign a station pass with cosign keyless (OIDC) -> Rekor transparency log
set -euo pipefail
PASS_FILE="${1:?usage: sign_pass.sh <pass.json>}"
sha256sum "$PASS_FILE" > "${PASS_FILE}.sha256"
cosign sign-blob --yes --bundle "${PASS_FILE}.bundle" "${PASS_FILE}.sha256"
echo "signed: ${PASS_FILE}.bundle (verify: cosign verify-blob --bundle ${PASS_FILE}.bundle --certificate-identity-regexp '.*' --certificate-oidc-issuer https://token.actions.githubusercontent.com ${PASS_FILE}.sha256)"
