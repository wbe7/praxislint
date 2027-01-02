# PraxisLint

## TLDR

- Parcel Desk · One order for two units reserved four. A worker restart repeated the write after the first commit. The API had accepted the order only once.
- **Suggested first step** · T1 · Prevent duplicate reservations before adding workers. A faster queue would still repeat the write.
- **Status** · ` SAMPLE `
- **Limitations** · Prepared evidence in service.txt and delivery.txt. No live systems, load tests, independent review or exhaustive coverage.
- **Keep** · The order and its outbox entry commit together. A repeated POST returns the original order ID (service.txt:4–5).
- **Suggested deferral** · Consider Kubernetes.
- **Rationale** · One team operates two VMs. No evidence ties the duplicate to the scheduler. · delivery.txt:8
- **Suggested trigger** · Reopen ADR-02 after two rollbacks exceed 15 minutes in one quarter.
- **Warning** · This sample is unlinked. It omits program coverage and handoff decisions. For a program report supply --program and the original --project if used.

## Scope

- **Revision** · ` parcel-1 `
- **Purpose and scope** · Synthetic training case. Trace one order from HTTP acceptance to warehouse reservation, then examine deployment and recovery.
- **Limitations** · Prepared evidence in service.txt and delivery.txt. No live systems, load tests, independent review or exhaustive coverage.
- **Catalog** · ` 79b013466cf64d8837f468292b2b6feb3530b39066055ed2eaf8ab7883026d42 `

## Keep

- The order and its outbox entry commit together. A repeated POST returns the original order ID (service.txt:4–5).
- Promote the same image and test a real reservation before shifting traffic (delivery.txt:3,9).

## Main risks

- T1 · Confirmed over-reservation after redelivery (service.txt:9).
- T2 · A stalled order can miss its five-minute target without warning (service.txt:12).

## Sample by area

- **Architecture and boundaries · ARC** · C4 context and container boundaries identify the relay and the warehouse. Preserve the two-VM decision in ADR-02 (service.txt:2–3, delivery.txt:8).
- **Documentation · DOC** · The one-reservation contract is explicit. Add recovery evidence alongside the objective (service.txt:1, delivery.txt:7).
- **Code and configuration · DEV** · The API and background roles use environment settings and replaceable services (delivery.txt:4).
- **Behavior testing · TST** · CI covers duplicate POSTs but misses the restart between commit and ACK (service.txt:11).
- **Security · SEC** · Keep tenant isolation on every query and the denial test. Production permissions were outside the sample (service.txt:4,11).
- **Privacy and data governance · PRV** · Bodies are excluded from logs. Retention of stored identifiers remains unknown (delivery.txt:6,10).
- **Contracts and integrations · API** · GET only reads status. Request identity is scoped to a store (service.txt:4–5,10).
- **State and recovery · DAT** · DAT-001 applies because the warehouse sums every row. A fresh row ID permits a repeated business effect (service.txt:7–9).
- **Reliability · REL** · REL-006 applies to delivery after restart. ACK after commit is necessary here but leaves a replay window (service.txt:6–9).
- **Performance · PERF** · No throughput data. Measure the oldest pending order before deciding whether capacity is the constraint (service.txt:12).
- **Observability and SRE · OBS** · OBS-003 applies to the queue. Depth alone cannot distinguish a recent arrival from a stuck job. Carry the request ID into worker logs (delivery.txt:6).
- **Delivery and operations · DEL** · DEL-002 applies at promotion. On parcel-1/W1 the probe confirmed order C and detected the denied write for D. Keep the rollback path (delivery.txt:9).
- **Dependencies and builds · SUP** · Pinned base and locked dependencies constrain build inputs. No independent provenance check (delivery.txt:2).
- **Kubernetes and infrastructure · OPS** · A two-hour objective and nightly snapshots do not establish recovery time. Request a timed restore and check outstanding orders (delivery.txt:7).
- **User journeys · UX** · 202 provides a status URL. There is no evidence of how a delayed order is explained to a buyer (service.txt:4).
- **Models, retrieval and inference · AI** · Excluded for this flow. The declared inventory contains no model calls (delivery.txt:10).
- **Agent-assisted development · AGT** · No agent deploys this release. Developer tooling was outside the review (delivery.txt:10).

## Requested topics

Reviewer notes for the listed objects only. Program coverage and handoff decisions are unchanged.

### Topic 1 · Operation replay

- From order submission to warehouse reservation.
- **PASS** · Single effect
  - **Scope and applicability** · API on a repeated POST
  - **Reason** · Repeating the same store request returns the original order ID.
  - **Source** · service.txt:4–5
- **FAIL** · Single effect
  - **Scope and applicability** · Worker on redelivery after a crash
  - **Reason** · After restart a second row raised the reservation from two units to four.
  - **Source** · service.txt:6–9
  - **Next step** · T1 · Enforce one reservation per order.

## Gaps and next checks

- Time a restore and reconcile the outstanding reservations before claiming the two-hour objective.
- Check production permissions and identifier retention with the service owner.

## Causes and handoff

- **T1 → proposal** · Reservation worker · service.txt:7 · Redelivery generates a fresh primary key. · A two-unit order holds four units.
- **T2 → proposal** · Queue monitoring · service.txt:12 · The dashboard counts messages without measuring wait time. · A single stuck order can age unnoticed.

## Proposals

- **Proposals from notes** · 2
- Independent review is required for proposals from notes. The owner decides.

## T1 · P1

- **Target** · Reservation worker
- **Basis** · One reservation per order (service.txt:1).
- **Source** · ` service.txt:7 `
- **Cause** · Redelivery generates a fresh primary key.
- **Consequence** · A two-unit order holds four units.
- **Priority rationale** · The supplied trace reaches the warehouse. Adding consumers increases concurrency without fixing replay.
- **Minimal change** · Reconcile historical duplicates, enforce unique order IDs and return the existing reservation on identical replay. Flag conflicting units.
- **Acceptance** · Crash after commit before ACK. Replaying A previously reserved four units. Expect one row with two units after restart.
- **Counterexample** · A separate order B for the same product still adds two units.

## T2 · P2

- **Target** · Queue monitoring
- **Basis** · Warn before the five-minute deadline (service.txt:1,12).
- **Source** · ` service.txt:12 `
- **Cause** · The dashboard counts messages without measuring wait time.
- **Consequence** · A single stuck order can age unnoticed.
- **Priority rationale** · A gap in detection is confirmed. No missed delivery was observed.
- **Minimal change** · Expose oldest outstanding age and alert at four minutes with a recovery link.
- **Acceptance** · Hold one job for four minutes. The current depth stays at one. The new warning fires and clears after completion.
- **Counterexample** · A burst of jobs all under one minute old does not trip the age warning.

## Now

- T1 · Prevent duplicate reservations before adding workers. A faster queue would still repeat the write.

## Next

- After T1, run the restart case in CI and retain the independent-order control.
- Add T2 before increasing concurrency. Use the lag signal during the restore drill.

## Later

- **Action** · Consider Kubernetes.
- **Reason** · One team operates two VMs. No evidence ties the duplicate to the scheduler.
- **Source** · ` delivery.txt:8 `
- **Suggested trigger** · Reopen ADR-02 after two rollbacks exceed 15 minutes in one quarter.
