#!/usr/bin/env bash
set -euo pipefail

# EC2 User data cho Amazon Linux 2023 tại us-east-1.
region=us-east-1
dnf install -y wget
install_dir="$(mktemp -d)"
trap 'rm -rf "$install_dir"' EXIT
wget --https-only -O "$install_dir/install" \
  "https://aws-codedeploy-${region}.s3.${region}.amazonaws.com/latestv2/install"
chmod u+x "$install_dir/install"
"$install_dir/install" auto
systemctl enable --now codedeploy-agent
systemctl is-active codedeploy-agent
