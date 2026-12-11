# Worked example — seat reservations

This fictional service illustrates one map. In a real map link each claim to its source and include every discovered boundary. Group cases only when they share the same controls, effects and failure semantics.

## Perimeter

| Edge | Contract and activation |
|---|---|
| Member API | `POST /holds` accepts organization and show. The authenticated member is the beneficiary. |
| Partner API | `POST /desk` also accepts the member. A build switch registers this route only in the venue edition. A runtime flag cannot add it to a basic build. |
| Reservation store | The API inserts a hold for an organization, member and show. These fields form the unique key. A scheduled job requests deletion of expired holds every five minutes. |
| Badge cache | The member handler reads the badge by member ID. The cache writer and invalidation policy are unknown. |
| Event broker and screen | After commit the API emits organization and show. The release configuration names `hold.v2`. The screen consumes `hold.v1`. A shared broker alone cannot establish delivery. |
| Build and runtime | The release selects the venue edition, disables booking and references an unavailable environment override. The manifest lists cache and database clients. Their runtime bindings are unverified. |

## Who can reserve?

The member gateway declares token verification. The handler checks organization before reading the badge. Either mismatch returns 403 before insertion. The desk gateway declares client certificate verification. Its handler checks venue membership and skips the badge. The reason for that exception is undocumented. Inspect the gateway configuration and any direct service routes before claiming enforcement.

Both handlers check for an empty show before the booking freeze. A missing flag enables booking by default. The declared release disables it. The effective value needs the environment override.

## Decision — a reservation survives a display outage

The box office accepts a delayed screen update to keep a confirmed reservation during an outage. The store is authoritative. This example assumes a documented decision. Without that evidence, report the observed ordering and leave intent open.

| Condition after authorization | Caller sees | Consequence |
|---|---|---|
| Empty show during freeze | 422 | No insertion |
| Valid show during freeze | 503 | No insertion |
| Enabled, insertion reports duplicate | 409 | No new notification |
| Insert and commit succeed, publish times out | Exception with unknown HTTP translation | The reservation can persist. Delivery is uncertain. A retry may return 409. |
| Publish returns normally | 201 | The screen can remain stale if the channels differ. |

The business requires release during a freeze. The scheduled job operates independently of the flag. No manual release operation has been found. A ten-minute expiry request and a five-minute schedule cannot establish exact reuse time without the deletion query and clock behavior.

## Implementation and checks

In this example, follow the build recipe to generated registration, gateway to handler, handler to reservation rule, transaction to event publisher and subscription to display. Reverse the path from a stale screen. Check the freeze, then the durable row, effective channels, delivery records and screen refresh.

A test that substitutes a publisher timeout and asserts one commit call shows the error path. It cannot prove call order, persistence or delivery. Check call order separately and verify durable state through a new database connection when execution is authorized. Link the specific assertions and missing integration proof.
