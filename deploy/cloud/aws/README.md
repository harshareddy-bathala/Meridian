# The platform tier on AWS

The commands that create the cloud host for the platform tier (D-129, Stage 36), in order, so that someone who was not there can build it again. Nothing here is needed to run Meridian: the deployment of record is one machine with `docker compose up` (D-130), and this host runs exactly that.

**What the host is**

- **Instance:** one arm64 instance in `ap-south-1`, `t4g.small` with 2 vCPUs and 2 GB plus 4 GB of swap, running Ubuntu 24.04. The platform image is published for arm64 (D-113). An account on AWS's Free plan may launch only free-tier types, which `t4g.small` is and `t4g.medium` is not; move to `t4g.medium` (4 GB) when the host's memory says so, by stopping the instance and changing its type.
- **Disk:** a 40 GB encrypted gp3 root volume, **kept if the instance is deleted**, because the database lives on it.
- **Inbound:** none. The Cloudflare tunnel dials out (D-088), and the shell is AWS Systems Manager's Session Manager, so there is no SSH key and no port 22.
- **Instance metadata:** requires a token (IMDSv2), with a hop limit of 1. Containers cannot reach the instance's role, only the host can.
- **Termination protection** is on.

The host is created with the AWS CLI v2 and an administrator profile, never the root user. Session Manager also needs its [plugin](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-install-plugin.html) on the machine you connect from.

```bash
export AWS_REGION=ap-south-1
NAME=meridian-platform
```

## 1. The role Session Manager needs

```bash
aws iam create-role --role-name "$NAME-ssm" \
  --assume-role-policy-document file://deploy/cloud/aws/ec2-trust.json
aws iam attach-role-policy --role-name "$NAME-ssm" \
  --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
aws iam create-instance-profile --instance-profile-name "$NAME-ssm"
aws iam add-role-to-instance-profile --instance-profile-name "$NAME-ssm" --role-name "$NAME-ssm"
```

## 2. A security group with no inbound rule

A new group allows all outbound traffic and no inbound traffic. Nothing is added to it.

```bash
VPC=$(aws ec2 describe-vpcs --filters Name=is-default,Values=true \
  --query 'Vpcs[0].VpcId' --output text)
SG=$(aws ec2 create-security-group --group-name "$NAME" --vpc-id "$VPC" \
  --description "Meridian platform: no inbound; the tunnel dials out" \
  --query GroupId --output text)
```

## 3. Create the instance

The image is Canonical's current Ubuntu 24.04 arm64, looked up through its public parameter rather than pinned by id, because the id changes with every release.

```bash
AMI=$(aws ssm get-parameter \
  --name /aws/service/canonical/ubuntu/server/24.04/stable/current/arm64/hvm/ebs-gp3/ami-id \
  --query Parameter.Value --output text)
SUBNET=$(aws ec2 describe-subnets \
  --filters Name=vpc-id,Values="$VPC" Name=availability-zone,Values="${AWS_REGION}a" \
  --query 'Subnets[0].SubnetId' --output text)

ID=$(aws ec2 run-instances \
  --image-id "$AMI" --instance-type t4g.small --subnet-id "$SUBNET" \
  --security-group-ids "$SG" --associate-public-ip-address \
  --iam-instance-profile Name="$NAME-ssm" \
  --metadata-options HttpTokens=required,HttpEndpoint=enabled,HttpPutResponseHopLimit=1 \
  --block-device-mappings '[{"DeviceName":"/dev/sda1","Ebs":{"VolumeSize":40,"VolumeType":"gp3","Encrypted":true,"DeleteOnTermination":false}}]' \
  --disable-api-termination \
  --user-data file://deploy/cloud/aws/cloud-init.yaml \
  --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$NAME}]" \
                       "ResourceType=volume,Tags=[{Key=Name,Value=$NAME}]" \
  --query 'Instances[0].InstanceId' --output text)
aws ec2 wait instance-status-ok --instance-ids "$ID"
```

**The public IPv4 address is for outbound traffic only:** image pulls, Cloudflare, the ingest sources. Nothing listens on it, and the tunnel does not care when it changes, so there is no Elastic IP.

## 4. A budget alert

The host runs on credit. A budget emails the account's owner before the credit is spent, at 50%, 80% and 100% of a monthly limit that is set here and written nowhere in this repository. It counts spending **before** credits are applied: a budget that counts credits sees a net cost near zero and never warns.

```bash
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
LIMIT=...   # the monthly limit, in USD
EMAIL=...   # where the warnings go
for pct in 50 80 100; do NOTES+="{\"Notification\":{\"NotificationType\":\"ACTUAL\",\"ComparisonOperator\":\"GREATER_THAN\",\"Threshold\":$pct,\"ThresholdType\":\"PERCENTAGE\"},\"Subscribers\":[{\"SubscriptionType\":\"EMAIL\",\"Address\":\"$EMAIL\"}]},"; done
aws budgets create-budget --account-id "$ACCOUNT" \
  --budget "{\"BudgetName\":\"$NAME\",\"BudgetLimit\":{\"Amount\":\"$LIMIT\",\"Unit\":\"USD\"},\"TimeUnit\":\"MONTHLY\",\"BudgetType\":\"COST\",\"CostTypes\":{\"IncludeCredit\":false,\"IncludeRefund\":false}}" \
  --notifications-with-subscribers "[${NOTES%,}]"
```

## 5. Connect

```bash
aws ssm start-session --target "$ID"
sudo cloud-init status --wait     # done when it prints "status: done"
sudo -iu meridian
cd /opt/meridian
```

## 6. Bring the platform up

As `meridian`, in `/opt/meridian`, following `docs/OPERATIONS.md` § Bring-up. Every `change-me` left in `deploy/.env` is a new random value, the public hostname is set, and the generated secrets move to files:

```bash
cp deploy/.env.example deploy/.env
while grep -q '=change-me$' deploy/.env; do
  sed -i "0,/=change-me$/s//=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')/" deploy/.env
done
sed -i 's|^PUBLIC_BASE_URL=.*|PUBLIC_BASE_URL=https://dash.meridian.org.in|; s|^TUNNEL_HOSTNAME=.*|TUNNEL_HOSTNAME=dash.meridian.org.in|' deploy/.env
python3 deploy/tools/rotate_secret.py init
python3 deploy/tools/rotate_secret.py set tunnel_token    # paste the token, then Enter and Ctrl-D
cp deploy/ingest.live.toml.example deploy/ingest.toml
sed -i 's|^raw_root = .*|raw_root = "/var/lib/meridian-ingest/raw"|' deploy/ingest.toml
install -d -m 700 deploy/secrets/ingest
python3 deploy/tools/rotate_secret.py set datadog_api_key # paste the Datadog API key, then Enter and Ctrl-D
sed -i 's|^DD_SITE=.*|DD_SITE=us5.datadoghq.com|' deploy/.env
```

The host is monitored by Datadog, not by the `metrics` profile (D-353); `docs/OPERATIONS.md` § Datadog, instead of the metrics profile applies its monitors.

The tunnel token comes from Cloudflare Zero Trust → Networks → Tunnels → `meridian`. Paste it at the prompt, never on a command line, where the shell's history would keep it. The tunnel's route for the dash hostname must be `http://front:8080`.

```bash
alias compose='docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.secrets.yml -f deploy/docker-compose.public.yml -f deploy/docker-compose.demo.yml -f deploy/docker-compose.ingest.yml -f deploy/docker-compose.datadog.yml'
compose pull
compose --profile demo up -d --wait
```

The demonstration fleet runs alongside the platform so the public views always show a fleet. Every figure from it is badged simulated (D-330). `ingest` is built on the host, because no registry publishes it (D-352). It starts with every source the live settings enable; before each source's first fetch, re-read its terms page in `ATTRIBUTION.md`, and record the fetch in `docs/OPERATIONS.md` § Element sets and the archive, and every source live. The image is pulled from GHCR, so the package must be public, or `docker login ghcr.io` must be run first (`docs/OPERATIONS.md` § Pull or build).

Then, once it answers, leave the `meridian` shell (`exit`) and, as the default user, start the timers cloud-init installed and check the public surface:

```bash
sudo systemctl enable --now meridian-backup.timer meridian-restore-drill.timer
python3 /opt/meridian/deploy/tools/verify_public_surface.py https://dash.meridian.org.in --burst 300
```

## 7. Offsite copies

The dumps and the ingest raw store share one disk with the database. A bucket in the same account keeps a copy off it. The instance role may list and write the bucket, never read or delete it, so a compromised host cannot destroy the history it copies. Reading a copy back is the operator's, with their own credentials.

From the machine you created the host from:

```bash
BUCKET="meridian-backups-$ACCOUNT"
aws s3api create-bucket --bucket "$BUCKET" --create-bucket-configuration LocationConstraint="$AWS_REGION"
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-versioning --bucket "$BUCKET" --versioning-configuration Status=Enabled
aws s3api put-bucket-lifecycle-configuration --bucket "$BUCKET" \
  --lifecycle-configuration file://deploy/cloud/aws/offsite-lifecycle.json
aws iam put-role-policy --role-name "$NAME-ssm" --policy-name offsite-write \
  --policy-document "$(sed "s/BUCKET/$BUCKET/g" deploy/cloud/aws/offsite-policy.json)"
```

Then on the host, as the default user:

```bash
sudo install -d -m 755 /etc/meridian
printf 'MERIDIAN_OFFSITE_BUCKET=%s\nAWS_REGION=%s\n' "<the bucket>" ap-south-1 | sudo tee /etc/meridian/offsite.env
sudo cp /opt/meridian/deploy/cloud/aws/meridian-offsite.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now meridian-offsite.timer
sudo systemctl start meridian-offsite.service && journalctl -u meridian-offsite --since -5min --no-pager
```

Copies are kept for 200 days, and a replaced version for 30. That is longer than the host keeps its own dumps (D-209), so the bucket also holds what the host has already pruned.

## Moving the host

Credit is per account and cannot be moved, so the platform moves instead, by `docs/OPERATIONS.md` § Restoring on another machine:

1. Build the new host from this file in the new account.
2. Restore the newest dump onto it, with the same token pepper, and unpack the newest copy of the ingest raw store into its `ingest-raw` volume.
3. Copy the tunnel token across, then stop the old host's stack. The tunnel follows whichever connector is running.

Stations notice nothing but a short gap, and they resend what was not acknowledged (D-129).

## A host for the 72-hour run

The acceptance run gets a host of its own, never the platform's (D-400): the same image, role and security group, a larger type that does not spend CPU credits, a disk that goes with it, and an end it cannot outlive. **It is created only on the operator's word, when the run is to start.** Steps 1 and 2 above are reused, and `$AMI`, `$SUBNET` and `$SG` are looked up as in step 3.

**First, the type and its price.** An account on AWS's Free plan cannot launch an 8 GB Graviton type. Use an account on the paid plan, whose credits still apply. Read the current hourly price for the region before launching:

```bash
TYPE=m7g.large   # 2 vCPU, 8 GB, not burstable; m6g.large if it is not offered
aws pricing get-products --region us-east-1 --service-code AmazonEC2 \
  --filters Type=TERM_MATCH,Field=instanceType,Value=$TYPE Type=TERM_MATCH,Field=regionCode,Value=$AWS_REGION \
            Type=TERM_MATCH,Field=operatingSystem,Value=Linux Type=TERM_MATCH,Field=tenancy,Value=Shared \
            Type=TERM_MATCH,Field=preInstalledSw,Value=NA Type=TERM_MATCH,Field=capacitystatus,Value=Used \
  --query 'PriceList[0]' --output text | python3 -c 'import json,sys; d=json.load(sys.stdin); t=next(iter(d["terms"]["OnDemand"].values())); print(next(iter(t["priceDimensions"].values()))["pricePerUnit"]["USD"], "USD an hour")'
```

Eighty hours of that, four days of a 40 GB gp3 volume and a public IPv4 address is the run's cost. Set a budget for the month of the run at the cap the team agreed, as in step 4, named `meridian-long-run`.

**The end it cannot outlive, before the host exists.** A guest timer alone is not enough: a setup that fails before the timer is set leaves none, and a reboot clears it. So the deadline is kept outside the host. An EventBridge Scheduler schedule terminates this one instance at a fixed time, with a role that may terminate that instance and nothing else. Make the role first, so it has propagated by the time the schedule needs it:

```bash
LR=meridian-long-run
aws iam create-role --role-name "$LR-deadline"   --assume-role-policy-document "$(sed "s/ACCOUNT/$ACCOUNT/" deploy/cloud/aws/deadline-trust.json)"
```

**Launch it, set to delete itself, and set the deadline at once.** The volume goes with the instance, there is no termination protection, and a shutdown from inside terminates it. Keep `$DEADLINE` and `$LRID`: every later step names them.

```bash
LRID=$(aws ec2 run-instances \
  --image-id "$AMI" --instance-type "$TYPE" --subnet-id "$SUBNET" \
  --security-group-ids "$SG" --associate-public-ip-address \
  --iam-instance-profile Name="$NAME-ssm" \
  --metadata-options HttpTokens=required,HttpEndpoint=enabled,HttpPutResponseHopLimit=1 \
  --block-device-mappings '[{"DeviceName":"/dev/sda1","Ebs":{"VolumeSize":40,"VolumeType":"gp3","Encrypted":true,"DeleteOnTermination":true}}]' \
  --instance-initiated-shutdown-behavior terminate \
  --user-data file://deploy/cloud/aws/cloud-init.yaml \
  --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$LR}]" \
                       "ResourceType=volume,Tags=[{Key=Name,Value=$LR}]" \
  --query 'Instances[0].InstanceId' --output text)
DEADLINE=$(date -u -d '+80 hours' +%Y-%m-%dT%H:%M:%S)   # the run, its settling and the copy
echo "$LRID ends at $DEADLINE UTC"
aws iam put-role-policy --role-name "$LR-deadline" --policy-name terminate-one --policy-document \
  "$(sed "s/REGION/$AWS_REGION/; s/ACCOUNT/$ACCOUNT/; s/INSTANCE/$LRID/" deploy/cloud/aws/deadline-policy.json)"
sleep 15   # an inline policy takes a moment to be usable by the scheduler
aws scheduler create-schedule --name "$LR-$LRID" \
  --schedule-expression "at($DEADLINE)" --schedule-expression-timezone UTC \
  --flexible-time-window Mode=OFF --action-after-completion DELETE \
  --target "{\"Arn\":\"arn:aws:scheduler:::aws-sdk:ec2:terminateInstances\",\"RoleArn\":\"arn:aws:iam::$ACCOUNT:role/$LR-deadline\",\"Input\":\"{\\\"InstanceIds\\\":[\\\"$LRID\\\"]}\"}"
aws scheduler get-schedule --name "$LR-$LRID" --query '[State,ScheduleExpression,Target.Input]'
```

The last command must print `ENABLED`, `at(<the deadline>)` and the instance id. **If it does not, or any step from here to the run's start fails, end the host and start again:** `aws ec2 terminate-instances --instance-ids "$LRID"`. Nothing else is billed once it is gone.

```bash
aws ec2 wait instance-status-ok --instance-ids "$LRID"
aws ssm start-session --target "$LRID"
```

**On the host, a second end and the checkout.** As the default user, wait for cloud-init, write the deadline down, and set a guest shutdown at the same time. It is the second guard, and a reboot clears it, so step 4 of the run re-arms it from the file:

```bash
sudo cloud-init status --wait
echo '<the deadline printed above>' | sudo tee /etc/meridian-long-run-deadline
sudo shutdown -h +$(( ($(date -u -d "$(cat /etc/meridian-long-run-deadline)Z" +%s) - $(date +%s)) / 60 ))
lsblk -o NAME,SIZE,MOUNTPOINT   # the root is nvme0n1: EBS appears as NVMe on Nitro
sudo systemctl enable --now meridian-backup.timer meridian-restore-drill.timer
```

The two timers are the nightly backup and the weekly restore drill, which the run exercises as service would.

**Then stop the host changing under the run** (D-414). Ubuntu's daily upgrade restarts every service whose libraries it replaced, and on the first cloud run it restarted the tool three hours before the end. The host is deleted after the run, so it goes without upgrades for its three days, and the pre-flight refuses to start while they are on. The copy's CLI image is pulled now, so the copy does not depend on a registry on the last day:

```bash
sudo systemctl disable --now apt-daily.timer apt-daily-upgrade.timer unattended-upgrades.service
echo '$nrconf{restart} = '"'"'l'"'"';' | sudo tee /etc/needrestart/conf.d/90-meridian-long-run.conf
sudo docker pull amazon/aws-cli:2.38.6@sha256:bdb0dd07c54dfc7fe6526387dcf23eaab269875a20d647ae4de8196ea04d6bd4
``` Then, as `meridian` in `/opt/meridian`, give the checkout its development configuration. Every `change-me` becomes a random value, and Prometheus gets the same metrics token as the platform, readable by its container:

```bash
cp deploy/.env.example deploy/.env
while grep -q '=change-me$' deploy/.env; do
  sed -i "0,/=change-me$/s//=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')/" deploy/.env
done
grep '^METRICS_TOKEN=' deploy/.env | cut -d= -f2- | tr -d '\n' > deploy/prometheus/metrics_token
chmod 644 deploy/prometheus/metrics_token
date -u +%Y-%m-%dT%H:%M:%SZ > runs-since   # the snapshot afterwards starts here
```

The stack uses these development secrets: the host is unreachable from outside, and nothing on it is published. Then run `docs/OPERATIONS.md` § The 72-hour acceptance run, from its pre-flight on.

**A commit with no published image** (one not yet on `main`) is built here and tagged as the registry would tag it, so the pre-flight's pin holds and the record names the commit and the digest (D-400, D-414). Build it as `meridian`, in `/opt/meridian`, after checking out the commit:

```bash
export MERIDIAN_IMAGE=ghcr.io/harshareddy-bathala/meridian:sha-$(git rev-parse --short=7 HEAD)
docker build -t "$MERIDIAN_IMAGE" -f deploy/Dockerfile \
  --label org.opencontainers.image.revision=$(git rev-parse HEAD) .
```

**Before the run, check the copy can be made.** The upload below needs the offsite bucket and the role's write policy from § 7 **on this account**. If the run's account is not the platform's, make them here first: § 7's first block, from the machine you created the host from. The host itself needs no `offsite.env` and no offsite timer.

**Copy the record off before the end, and check it.** The record is the run's directory, the sealed faults and a raw snapshot covering the run, which `docs/OPERATIONS.md` § The 72-hour acceptance run needs to build the report. The snapshot can only be taken while the database exists, so the host makes the copy itself. `long-run-copy.sh` waits for the run to exit, or until 50 minutes before the deadline, then exports the snapshot, packs the record with its sha256 and uploads both. Install it with a timer for 330 minutes before the deadline, as the default user, before starting the run:

```bash
sudo install -m 755 /opt/meridian/deploy/cloud/aws/long-run-copy.sh /usr/local/sbin/meridian-long-run-copy
sudo install -d /etc/meridian
echo 'MERIDIAN_OFFSITE_BUCKET=<the bucket>' | sudo tee /etc/meridian/long-run-copy.env
sudo cp /opt/meridian/deploy/cloud/aws/meridian-long-run-copy.service /etc/systemd/system/
AT=$(date -u -d @$(( $(date -u -d "$(cat /etc/meridian-long-run-deadline)Z" +%s) - 330 * 60 )) '+%F %T')
printf '[Unit]\nDescription=Copy the 72-hour run'"'"'s record on its last day\n[Timer]\nOnCalendar=%s UTC\nPersistent=true\n[Install]\nWantedBy=timers.target\n' "$AT" \
  | sudo tee /etc/systemd/system/meridian-long-run-copy.timer
sudo systemctl daemon-reload && sudo systemctl enable --now meridian-long-run-copy.timer
systemctl list-timers meridian-long-run-copy.timer --no-pager
```

To copy by hand instead, once the run has exited: `sudo env MERIDIAN_OFFSITE_BUCKET=<the bucket> /usr/local/sbin/meridian-long-run-copy`. Its log is `journalctl -u meridian-long-run-copy`.

The key is the instance's id, so no other rehearsal's upload can replace this one. The role may write the bucket and never read it, so check the copy from the machine you created the host from, with your own credentials, **before ending the host**:

```bash
mkdir -p "long-run-$LRID" && cd "long-run-$LRID"
aws s3 cp "s3://<the bucket>/long-run/$LRID/" . --recursive
sha256sum -c long-72h.tgz.sha256 && tar -xzf long-72h.tgz
uv run meridian snapshot verify data/datasets/snapshots/*/
```

**Then end it and its deadline:**

```bash
aws ec2 terminate-instances --instance-ids "$LRID"
aws scheduler delete-schedule --name "$LR-$LRID"
aws iam delete-role-policy --role-name "$LR-deadline" --policy-name terminate-one
aws iam delete-role --role-name "$LR-deadline"
```

`COPY-NOTES.txt`, at the archive's root, says what the copy holds and what it could not find: a run that never reached its judgement has no `data/datasets/faults`, and the copy says so rather than stopping. If the copy cannot be verified, the host is still there to try again, until the deadline ends it. Afterwards, `aws ec2 describe-instances --filters Name=tag:Name,Values=$LR` should list it as `terminated`, and `aws ec2 describe-volumes --filters Name=tag:Name,Values=$LR` should list nothing.
