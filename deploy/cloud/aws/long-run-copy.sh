#!/bin/bash
# Copy the 72-hour run's record off its host before the deadline ends it (D-400).
#
# The record is the run's directory, the sealed faults and a raw snapshot
# covering the run: what docs/OPERATIONS.md § The 72-hour acceptance run needs
# to build the report. The snapshot can only be taken while the database
# exists, so this runs on the host, before the deadline terminates it.
#
# It waits for the run to exit, or until 50 minutes before the deadline in
# /etc/meridian-long-run-deadline, whichever comes first, so a run that
# overstays still leaves a copy. The archive goes to the offsite bucket under
# the instance's id with its sha256; the role may write there, never read.
#
# Run as root: from meridian-long-run-copy.service, or by hand once the run
# has exited. MERIDIAN_OFFSITE_BUCKET names the bucket. Installed by
# deploy/cloud/aws/README.md § A host for the 72-hour run.
set -uo pipefail
: "${MERIDIAN_OFFSITE_BUCKET:?set MERIDIAN_OFFSITE_BUCKET}"
latest=$(( $(date -u -d "$(cat /etc/meridian-long-run-deadline)Z" +%s) - 50 * 60 ))
while systemctl is-active -q meridian-long-run && [ "$(date +%s)" -lt "$latest" ]; do
  sleep 60
done
echo "run state: $(systemctl is-active meridian-long-run) at $(date -u +%FT%TZ)"
cd /opt/meridian || exit 1
sudo -u meridian bash -c '
  mkdir -p data/datasets
  docker compose -f deploy/docker-compose.yml run --rm --no-deps --user "$(id -u):$(id -g)" \
    -v "$PWD/data/datasets:/datasets" -e MERIDIAN_DATASETS_ROOT=/datasets \
    api meridian snapshot export --since "$(cat runs-since)"' || exit 1
snap=$(ls -dt data/datasets/snapshots/*/ | head -1)
tar -czf /tmp/long-72h.tgz runs/long-72h data/datasets/faults "$snap" || exit 1
(cd /tmp && sha256sum long-72h.tgz > long-72h.tgz.sha256)
imds=$(curl -sX PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')
meta() { curl -s -H "X-aws-ec2-metadata-token: $imds" "http://169.254.169.254/latest/meta-data/$1"; }
id=$(meta instance-id)
region=$(meta placement/region)
for f in long-72h.tgz long-72h.tgz.sha256; do
  docker run --rm --network host -e AWS_REGION="$region" -v /tmp:/tmp \
    amazon/aws-cli:2.38.6@sha256:bdb0dd07c54dfc7fe6526387dcf23eaab269875a20d647ae4de8196ea04d6bd4 \
    s3 cp "/tmp/$f" "s3://$MERIDIAN_OFFSITE_BUCKET/long-run/$id/$f" || exit 1
done
echo "copied to s3://$MERIDIAN_OFFSITE_BUCKET/long-run/$id/ at $(date -u +%FT%TZ)"
