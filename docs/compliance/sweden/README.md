# Swedish / EU deployment pack

These templates are implementation aids for organizations considering OpenWorkGraph in Sweden or the EU. They are **not legal advice** and do not determine the lawful basis, proportionality, collective-bargaining duties, or controller/processor roles for a particular deployment. The deploying organization should involve its data-protection officer/privacy counsel and, where relevant, worker representatives before rollout.

OpenWorkGraph is designed to support a privacy-minimizing deployment: local-first capture, by default no typed text, no clipboard contents, no ordinary key identities, no screenshot bytes in the Gateway contract, configurable retention/deletion, and the ability to prefer aggregate/process-level analysis over individual traces. Those technical properties do not by themselves make a deployment GDPR-compliant.

## Privacy-first mode

In the Gateway admin console, **Sharing policy → Fill in Privacy-first settings** sets the strict choices below in one step.
Review them, then save.

| Setting | Value |
|---|---|
| The most an employee can choose to record | Standard: no text from pages and apps, no pictures, no copied text |
| Pictures of screens | Off |
| Listening and meeting transcripts | Off |
| Text and pictures kept on the computer | 7 days at most, should you allow some of them later |
| Window and page titles shared | No |
| Names in what AI apps read | Replaced by tokens |
| Team reports | Only patterns from five people or more |

What to know about it:

- **It only takes away.** An organization cannot turn recording on, and text, pictures and sound never reach the Gateway.
- **Employees see it**, before they join, under Privacy in their own OpenWorkGraph and on their `/me` page.
- **When a limit is lifted, nothing starts again by itself.** The employee has to choose it again.
- **It reaches a computer at its next sync** and needs a version of OpenWorkGraph that has this feature. An older version ignores it.
- **It stays in force offline** and ends when the computer leaves the organization.
- **It is a setting, not a lock.** Someone who controls their own computer can get around it.
- **It does not cover the activity history** (apps, windows, times). How long that is kept on the computer is the employee's
  choice, and the Gateway's own retention is a separate setting.
- **It does not switch off reading one person's shared activity.** Who may do that follows from the access you grant.

Without a Gateway, IT can put the same limits in `config.json` on managed computers:

```json
{"organization_recording_limits": {"recording_max_level": "standard", "recording_block_screens": true,
  "recording_block_sound": true, "recording_max_days": 7}}
```

These settings follow the principles of collecting little and keeping it briefly. Whether a deployment is lawful still depends
on its purpose, necessity, information to employees and any impact assessment.

## Templates

- [DPIA template](DPIA_TEMPLATE.md)
- [Employee transparency notice](EMPLOYEE_TRANSPARENCY_NOTICE.md)
- [MBL and co-determination note](MBL_AND_DEPLOYMENT.md)
- [Purpose limitation and data minimization](PURPOSE_AND_DATA_MINIMIZATION.md)
- [Deployment checklist](DEPLOYMENT_CHECKLIST.md)

## Official Swedish sources

- IMY, *Grundläggande principer – personuppgifter i arbetslivet*: https://www.imy.se/verksamhet/dataskydd/dataskydd-pa-olika-omraden/arbetsliv/tillaten-behandling--vilka-krav-galler/grundlaggande-principer/
- IMY, *Kontroll och övervakning av anställda*: https://www.imy.se/verksamhet/dataskydd/dataskydd-pa-olika-omraden/arbetsliv/kontroll-och-overvakning-av-anstallda/
- IMY, *Konsekvensbedömning – personuppgifter i arbetslivet*: https://www.imy.se/verksamhet/dataskydd/dataskydd-pa-olika-omraden/arbetsliv/tillaten-behandling--vilka-krav-galler/konsekvensbedomning/
- IMY, *Information till anställda*: https://www.imy.se/verksamhet/dataskydd/dataskydd-pa-olika-omraden/arbetsliv/tillaten-behandling--vilka-krav-galler/information-till-anstallda/
- Sveriges riksdag, Lag (1976:580) om medbestämmande i arbetslivet: https://www.riksdagen.se/sv/dokument-och-lagar/dokument/svensk-forfattningssamling/lag-1976580-om-medbestammande-i-arbetslivet_sfs-1976-580/

The templates intentionally favor narrow stated purposes, aggregate analysis where possible, short retention, role-based access, transparency before collection, and documented review before expanding a deployment.