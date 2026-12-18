#!/bin/bash
# Copy the 72-hour run's record off its host before the deadline ends it (D-400).
#
# The record is the run's directory, the sealed faults and a raw snapshot
# covering the run: what docs/OPERATIONS.md § The 72-hour acceptance run needs
# to build the report. The snapshot can only be taken while the database
# exists, so this runs on the host, before the deadline terminates it.
#
# It waits for the run's tool to exit, or until 50 minutes before the deadline
# in /etc/meridian-long-run-deadline, whichever comes first, so a run that
# overstays still leaves a copy. The tool is found by its command line, not by
# its unit, so a run started as a user unit or resumed under another name is
# waited for too. The archive goes to the offsite bucket under the instance's
# id with its sha256; the role may write there, never read.
#
# A part that is missing never stops the copy, and never goes unsaid (D-414):
# a run that stopped before sealing has no data/datasets/faults, and a failed
# export has no snapshot, but the rest is still worth keeping. COPY-NOTES.txt,
# at the archive's root, says what is in it and what is not. Only a failure to
# pack or upload what exists fails the copy.
#
# Run as root: from meridian-long-run-copy.service, or by hand once the run
# has exited. MERIDIAN_OFFSITE_BUCKET names the bucket. Installed by
# deploy/cloud/aws/README.md § A host for the 72-hour run.
set -uo pipefail
: "${MERIDIAN_OFFSITE_BUCKET:?set MERIDIAN_OFFSITE_BUCKET}"
latest=$(( $(date -u -d "$(cat /etc/meridian-long-run-deadline)Z" +%s) - 50 * 60 ))
running() { pgrep -f 'deploy/tools/long_run\.py' > /dev/null; }
while running && [ "$(date +%s)" -lt "$latest" ]; do
  sleep 60
done
notes=/tmp/COPY-NOTES.txt
{
  echo "copied at $(date -u +%FT%TZ)"
  if running; then echo "the run's tool was still running: the deadline was near"
  else echo "the run's tool had exited"; fi
} > "$notes"
cd /opt/meridian || exit 1
if sudo -u meridian bash -c '
  mkdir -p data/datasets
  docker compose -f deploy/docker-compose.yml run --rm --no-deps --user "$(id -u):$(id -g)" \
    -v "$PWD/data/datasets:/datasets" -e MERIDIAN_DATASETS_ROOT=/datasets \
    api meridian snapshot export --since "$(cat runs-since)"'; then
  snap=$(ls -dt data/datasets/snapshots/*/ 2> /dev/null | head -1)
else
  snap=""
  echo "missing: the raw snapshot, whose export failed (see this unit's journal)" >> "$notes"
fi
parts=()
for part in runs/long-72h data/datasets/faults ${snap:+"$snap"}; do
  if [ -e "$part" ]; then
    parts+=("$part")
    echo "included: $part" >> "$notes"
  else
    echo "missing: $part" >> "$notes"
  fi
done
[ -d data/datasets/faults ] || echo "  no sealed fault run: the run did not reach its judgement" >> "$notes"
cat "$notes"
tar -czf /tmp/long-72h.tgz "${parts[@]}" -C /tmp COPY-NOTES.txt || exit 1
(cd /tmp && sha256sum long-72h.tgz > long-72h.tgz.sha256) || exit 1
imds=$(curl -sX PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')
meta() { curl -s -H "X-aws-ec2-metadata-token: $imds" "http://169.254.169.254/latest/meta-data/$1"; }
id=$(meta instance-id)
region=$(meta placement/region)
[ -n "$id" ] && [ -n "$region" ] || { echo "the instance metadata could not be read"; exit 1; }
upload() {
  docker run --rm --network host -e AWS_REGION="$region" -v /tmp:/tmp \
    amazon/aws-cli:2.38.6@sha256:bdb0dd07c54dfc7fe6526387dcf23eaab269875a20d647ae4de8196ea04d6bd4 \
    s3 cp "/tmp/$1" "s3://$MERIDIAN_OFFSITE_BUCKET/long-run/$id/$1"
}
for f in long-72h.tgz long-72h.tgz.sha256; do
  # Three tries a minute apart: a network blip must not cost the run its record.
  upload "$f" || { sleep 60; upload "$f"; } || { sleep 60; upload "$f"; } || exit 1
done
echo "copied to s3://$MERIDIAN_OFFSITE_BUCKET/long-run/$id/ at $(date -u +%FT%TZ)"
