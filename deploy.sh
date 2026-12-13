#!/bin/sh
# Copy the Wattfish RPM to a Sailfish OS device, install it with devel-su and
# remove the RPM from the device again.
#
#   ./deploy.sh [path/to/wattfish-*.rpm]
#
# Asks for the device IP. The developer mode password is entered twice:
# once for SSH (one shared connection for all steps) and once for devel-su.
set -eu

ROOT=$(cd "$(dirname "$0")" && pwd)
USER_NAME=defaultuser
DEFAULT_IP=192.168.2.15

# ---- which RPM ----------------------------------------------------------------
if [ $# -ge 1 ]; then
    RPM=$1
else
    RPM=$(ls -t "$ROOT"/build-aarch64/RPMS/wattfish-*.aarch64.rpm 2>/dev/null | head -n 1 || true)
fi
if [ -z "${RPM:-}" ] || [ ! -f "$RPM" ]; then
    echo "No RPM found. Build it first:" >&2
    echo "  mkdir -p build-aarch64 && cd build-aarch64 && sfdk -c target=SailfishOS-5.1.0.11-aarch64 build .." >&2
    exit 1
fi
RPM_NAME=$(basename "$RPM")
echo "RPM: $RPM_NAME"

printf "Device IP [%s]: " "$DEFAULT_IP"
read -r IP
IP=${IP:-$DEFAULT_IP}

TARGET="$USER_NAME@$IP"
REMOTE_RPM="/home/$USER_NAME/$RPM_NAME"
TMP=$(mktemp -d)
# one SSH connection for all steps -> the SSH password is asked only once
SSH_OPTS="-o ControlMaster=auto -o ControlPath=$TMP/cm -o ControlPersist=300 -o ConnectTimeout=10"

# Remove the RPM from the device and close the shared connection; runs on every
# exit. No parameters, uses COPIED (1 = RPM was uploaded), SSH_OPTS, TARGET,
# REMOTE_RPM, RPM_NAME and TMP.
cleanup() {
    if [ "${COPIED:-0}" = 1 ]; then
        # shellcheck disable=SC2086
        ssh $SSH_OPTS "$TARGET" "rm -f '$REMOTE_RPM'" \
            && echo "Removed $RPM_NAME from the device." \
            || echo "Warning: could not remove $REMOTE_RPM from the device." >&2
    fi
    # shellcheck disable=SC2086
    ssh $SSH_OPTS -O exit "$TARGET" 2>/dev/null || true
    rm -rf "$TMP"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

echo "Connecting to $IP (SSH password) ..."
# shellcheck disable=SC2086
ssh $SSH_OPTS "$TARGET" true

echo "Uploading ..."
# shellcheck disable=SC2086
scp -q $SSH_OPTS "$RPM" "$TARGET:$REMOTE_RPM"
COPIED=1

echo "Installing (devel-su password) ..."
# shellcheck disable=SC2086
ssh -t $SSH_OPTS "$TARGET" "devel-su pkcon -y install-local '$REMOTE_RPM'"

# take over login data / security code of the former MG4App (no-op otherwise)
# shellcheck disable=SC2086
ssh $SSH_OPTS "$TARGET" "wattfish-cli migrate" || true

echo "Wattfish installed."
