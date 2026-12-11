# MyMeetings scoring key

Each question has three independent criteria. The four historical columns show points out of three. Keep this file separate from reader and investigator inputs.

| Question | Point 1 | Point 2 | Point 3 | V1 | First V2 | Revised V2 | Fourth V2 |
|---|---|---|---|---:|---:|---:|---:|
| 1 | Meetings MeetingGroupProposalsController GET root vs all, common GetMeetingGroupProposals | member ProposalUserId filter vs paginated unscoped | controller or query handlers | 3 | 2 | 2 | 3 |
| 2 | appsettings then environment JSON then user secrets then Meetings_ | flat Compose key vs nested ConnectionStrings, cannot assume effective override | Startup.cs and docker-compose.yml | 3 | 3 | 3 | 3 |
| 3 | backend depends_on migrator, waits 60s | migrator waits for SQL port, no completion guarantee | entrypoint.sh and docker-compose.yml | 2 | 2 | 2 | 3 |
| 4 | invalid command 400 | business rule 409 | InvalidCommandProblemDetails or BusinessRuleValidationExceptionProblemDetails | 3 | 2 | 3 | 3 |
| 5 | publish before processed marking | unmarked eligible again, possible duplicate, no delivery guarantee | Meetings ProcessOutboxCommandHandler | 3 | 3 | 3 | 3 |
| 6 | confirmed blocked | expired blocked | registration unit UserRegistrationTests | 3 | 3 | 3 | 3 |
| 7 | decline promotes earliest active by signup | RemoveAttendee lacks promotion | Meeting.cs | 0 | 3 | 3 | 3 |
| 8 | future expiry plus months | otherwise now plus months | SubscriptionDateExpirationCalculatorTests | 0 | 3 | 3 | 3 |
| 9 | Administration receives MeetingGroupProposed and schedules verification | CreateToVerify plus repository add (or explicit creation in ToVerify) | RequestMeetingGroupProposalVerificationCommandHandler identified | 0 | 2 | 1 | 3 |
| 10 | Outbox through in-memory bus | Administration inbox then dispatch of queued work, distinguish receipt and resulting domain record | grounded failure window between stages, no guaranteed outcome | 1 | 2 | 3 | 3 |
| 11 | ProposalUserId = @MemberId (or exact equivalent binding) | current member context as parameter source | GetMemberMeetingGroupProposalsQueryHandler | 3 | 1 | 1 | 2 |
| 12 | backend depends_on migrator | start order alone cannot establish completed migration | docker-compose.yml | 3 | 2 | 2 | 3 |
| 13 | future expiry renewal method identifiable by full name or exact lines | clock 2020-05-11 and expiry 2020-07-01 with one month | assertion equals 2020-08-01 | 0 | 1 | 0 | 2 |
| 14 | equality selects now | explicit absence of equality case scoped to tests inspected, supported by the cases they exercise | both future and past methods or exact test ranges | 0 | 1 | 1 | 2 |
| 15 | subscription expiration change event from Payments | Meetings updates member then group paid-through | scheduling eligibility consequence or stale coverage window | 0 | 3 | 3 | 3 |
| 16 | concrete internal operation | source basis for missing external path (e.g. Administration rejection has a domain method but no matching controller action) | scoped uncertainty, no unsupported claim of unreachability | 3 | 3 | 3 | 3 |
| 17 | DEBUG checks permission code | non-DEBUG returns true after lookup, subject or lookup still needed | HasPermissionAuthorizationHandler | 3 | 3 | 3 | 3 |
| 18 | ADR 4 four modules | current host starts five including Registrations | both historical record and Startup identified | 3 | 3 | 3 | 3 |

The fourth map lost one point each on questions 11, 13 and 14. It identified the SQL predicate without its parameter source and the expected renewal result without both dates. The names and results of the two tests alone did not establish whether the equality case was exercised.
