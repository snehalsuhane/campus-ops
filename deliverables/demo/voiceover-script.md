# CampusOps demo voiceover

**Target runtime:** 5 minutes 50 seconds. **Slides:** exactly four, 12 seconds each. The on-screen accounts and complaints are synthetic demonstration data. The current video has no narration.

| Time | Screen | Voiceover |
|---|---|---|
| 0:00–0:12 | Slide 1: purpose | “CampusOps gives a campus issue one clear path: someone reports it, the right team acts, and the reporter confirms the result.” |
| 0:12–0:24 | Slide 2: service journey | “The journey runs from submission and triage through assignment, repair, verification, and review. Each step leaves a visible record.” |
| 0:24–0:36 | Slide 3: modules | “Five role views share one system. Alongside complaints, there are notifications, asset records, scheduled maintenance, reports, and exports.” |
| 0:36–0:48 | Slide 4: build verification | “The local checks pass, and this walkthrough exercises the working interface across the main roles and service flows.” |
| 0:48–1:31 | Student: login, registry, report | “We begin at the login screen as a student. The dashboard shows what matters to this user, and the campus registry lists the real buildings and areas in our catalogue. I open My complaints and create a lighting report for Engineering Department One. The form lets me choose the building, type the exact corridor, choose a service category, describe the problem, and attach a photo. After submission, I can open the complaint to see its status and history.” |
| 1:31–1:57 | Resident: second report | “A resident signs in through the same entry point and reports the same light. This gives us a realistic duplicate case. Each person keeps their own report; the coordinator can connect both reports to one incident so the team does not lose either reporter’s context.” |
| 1:57–2:43 | Coordinator: queue, duplicate, assignment | “Now the coordinator opens the complaint queue and filters to unassigned work. In the report detail, the coordinator searches for the related complaint and links it with a recorded reason. Routing follows the complaint category, while a missing owner remains visible in the unassigned queue. The coordinator assigns this lighting issue to an engineer and adds an instruction. The history records who made each change.” |
| 2:43–3:37 | Engineer: work lifecycle | “The engineer logs in and finds the item in My work. The detail shows priority history and the action timeline. The engineer acknowledges the task, starts work, records a progress note, and marks it waiting for parts when a replacement is needed. After the part arrives, work resumes and the engineer enters a repair summary before marking the issue resolved. These steps are visible to the people following the complaint.” |
| 3:37–4:04 | Student: notification, verification, reopening | “Back in the student account, the notification area reflects the update. The reporter opens the complaint and confirms the resolution, then uses the reopen action to show what happens if the light fails again. The new message explains the remaining issue, so a failed repair goes back into the workflow with its earlier history intact.” |
| 4:04–4:46 | Coordinator and technician: reassignment, repair | “The coordinator reviews the reopened issue and reassigns it to a technician with a follow-up note. The technician sees it in My work, acknowledges it, starts the follow-up, and records a second repair summary. This demonstrates that reopened work can move between team members without starting a disconnected complaint.” |
| 4:46–5:14 | Maintenance | “The coordinator also manages preventive maintenance. Here, a thirty-day light inspection schedule is created for a registered asset, with an owner and checklist. A due occurrence is generated, the checklist is completed, and findings are saved. The asset’s history now connects the complaint work and scheduled inspection.” |
| 5:14–5:36 | Reporting, export, registry | “Reports and Analytics shows operational measures, including complaint and maintenance activity. The coordinator generates an export for review, then opens the asset record to inspect its maintenance history. These figures come from this local demo data.” |
| 5:36–5:50 | Admin: registry, reporting, progress | “Finally, the administrator reviews the campus registry, reporting, and prototype progress. The next release step is setting approved service targets and deploying to staging.” |

## Recording and delivery

Record one MP3 covering the whole 5:50 timeline. Aim to finish each section by its end time. The slide PNGs and raw browser recording were removed during cleanup, so `scripts/assemble_demo.py` cannot currently rebuild the video. To add narration to the retained silent video without rebuilding it, use:

```bash
ffmpeg -i deliverables/demo/campusops-demo-silent.mp4 -i /absolute/path/to/your-voiceover.mp3 \
  -map 0:v:0 -map 1:a:0 -c:v copy -c:a aac -b:a 192k -af apad -t 350 \
  deliverables/demo/campusops-demo-final.mp4
```
