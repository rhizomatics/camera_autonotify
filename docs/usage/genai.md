---
icon: material/creation-outline
description: Notifications from what Frigate's generative AI says about a review, by its threat level, reports of the day or of anything suspicious every few hours, and rules to set the priority of any notification by what it says.
---
# Frigate GenAI

## Notifications

Frigate can have a generative AI model look at what its cameras saw. Camera Auto Notify uses what comes back to update the review's notification, so the phone ends up with a short account of what happened rather than only
"Person detected".

Frigate has two GenAI features, and both are used if Frigate has them on:

| Feature | Frigate setting | What it gives |
|---------|-----------------|---------------|
| Review summaries | `review.genai` | A title, a short summary and a **threat level** for the whole review, once it's over |
| Object descriptions | `objects.genai` | A description of each object tracked, written as the prompt asks |

Frigate runs its GenAI itself, whenever its config says to, so Camera Auto Notify only chooses whether to use what it says and how long to wait for it. An analyzer such as LLM Vision is the other way round, called by Camera Auto Notify when it chooses: see [Vision Analysis](vision_analysis.md) for both.

Nothing needs setting up in Home Assistant beyond Frigate itself. The *Advanced - Frigate GenAI* section of a camera's or zone's settings appears once Frigate has either feature on for it, and its *Vision Analysis* section has *Use Frigate GenAI reviews*, on, to stop using Frigate's review summaries, such as when an analyzer does better. That only chooses whether they're used: Frigate still makes them, and its provider still charges for them, until review GenAI is switched off in Frigate's config. Object descriptions are chosen in *Advanced - Frigate GenAI*.

![Main GenAI Options for Camera](../assets/screenshots/camera_genai_options.png){width=400}

## Review Summaries

A review summary takes the place of the review's notification once the review is over. Its title becomes the notification's title, and its short summary the message, followed by any of the camera's `additional_concerns` that were seen.

The priority comes from the summary's threat level:

| Threat level | Meaning | Priority, by default |
|--------------|---------|----------------------|
| 0 | Normal | `medium` |
| 1 | Suspicious | `high` |
| 2 | Critical | `critical` |

What counts as suspicious or critical is Frigate's to decide, through its `activity_context_prompt`, which can be
written for your own property. The priority for each level can be changed in the camera's *Vision Analysis* settings, and
*Lowest threat level* leaves out summaries below the one chosen. They apply as well to what a vision analysis service
such as [LLM Vision](llm_vision.md) says.

With *Sound only the first* on, a summary at level 0 replaces the notification silently, while a summary at level 1
or 2 sounds, since it says something more urgent than the review did.

A review may not get a summary, if Frigate's GenAI doesn't make one for it. Its notification then stays as it was,
or as its descriptions left it.

## Object Descriptions

A description is of one object, the person or car, so a review can have several. Each takes the place of the
review's notification as it comes, whether it comes before the review's own messages or after the review has
ended, for as long as *Wait for GenAI* allows. A summary that follows takes the place of the descriptions.

A description has no structure, so its priority can only come from what the prompt asks the model to write, and a
[rule](#rules) to read it. A description that starts with the risk level makes that easy.

Frigate also describes objects it didn't make a review of, such as a person outside the zones a camera's alerts
need. These are left out, since Frigate decided they weren't worth reviewing, unless *Descriptions without a review*
is switched on for the camera. Zones never have these, since a description doesn't say which zone the object was
in.

### A Prompt to Start From

Start the object prompt in Frigate's `objects.genai.prompt` with this, then describe the property, the cameras and
who is usually around:

```text
Analyze the {label} in these images from the {camera} security camera. Begin the summary with the risk level in
upper case, one of NO RISK, LOW RISK, MEDIUM RISK, HIGH RISK or CRITICAL RISK. Keep it short. Focus on the actions,
behavior, and potential intent of the {label}, rather than just describing its appearance.
```

## The Image

What GenAI adds, a review summary or an object description, has its own image, *Image shown* in the *Vision Analysis* section of *Global
Settings*, which each camera or zone can change with *Image shown* in its *Vision Analysis* settings. It's Frigate's animated GIF preview to begin
with, of the first 20 seconds of the event, the same GIF Frigate's own review shows, so the notification shows what
GenAI looked at. The preview has no bounding box or crop, and is made from the camera's recordings, so for a camera
Frigate doesn't record, the camera's own *Image* is shown instead. The camera's own *Image* is still used for the
review's first notification and its other updates, the snapshot with the object's bounding box to begin with.

## When GenAI Is Late

A summary can only come once Frigate has ended the review, at least its `cutoff_time` after the object was last seen,
40 seconds for alerts by default, and then GenAI takes its time, longer when its provider is busy. So it's usually a
minute or two after what it describes, and now and then more, yet would read as though it's happening now. In each
camera's or zone's *Late Analysis* settings, which apply as well to what a vision analysis service such as
[LLM Vision](llm_vision.md) says of a review:

| Setting | Default | What it does |
| ------- | ------- | ------------ |
| Say how long ago after | 2 minutes | Starts the message with how long ago what it describes ended, such as "Ended 3 minutes ago: A van parks in the pend", once it's at least this late. Not said by a voice assistant. 0 never says it |
| Late after | 5 minutes | When it counts as late, for the two below. 0 never |
| Late priority | As it is | The priority of a late summary at normal threat level, or a late description, or *Don't notify*. Suspicious and critical summaries keep their own, a rule can still give it one, and like any update it only sounds when above the review's own |
| Late scenarios | None | Supernotify scenarios added to a late one, with Supernotify |

How late is measured from when the review, or the object described, ended, so a long review, or a van parked for an
hour, isn't late if GenAI was quick once it was over.

### Late, Unless the Alarm Is Set

Whether a late one is worth hearing usually depends on who's home, which is Supernotify's to decide. A scenario given
in *Late scenarios* is applied to a late one whatever its own conditions, so it only marks it, and scenarios of your
own act on that mark, such as one switching every delivery off for a late low or medium priority notification while
the alarm is disarmed, so that armed, everything is heard. With `genai_late` chosen in *Late scenarios*:

```yaml
genai_late: {}
quiet_when_late:
  conditions:
    - condition: template
      value_template: "{{ 'genai_late' in applied_scenarios and notification_priority in ['low', 'medium'] }}"
    - condition: state
      entity_id: alarm_control_panel.home_alarm_control
      state: disarmed
  delivery:
    .*:
      enabled: false
```

See Supernotify's [Scenarios](https://supernotify.rhizomatics.org.uk/latest/configuration/scenarios/).

### Periodic Reports

Where Frigate makes GenAI review summaries, a periodic report can be generated, written by Frigate's GenAI from reviews in that period, which could be a day, or every few hours, and only when GenAI saw something suspicious in those hours. Frigate needs to be 0.17 or later.

It needs Supernotify, and goes by e-mail, or whichever Supernotify deliveries you choose instead, such as Telegram, being too long for a phone's notification or a voice assistant. Set it in the *Frigate GenAI Periodic Report* section of *Global Settings*. Each report is written by Frigate's GenAI provider, so is subject to its charges and limits.

This is the same report as available from the `frigate.review_summarize` action. Camera Auto Notify sends one once a day to begin with, a little after midnight, of the day before, titled such as "Frigate report for Tuesday 10 November". The Frigate server's name is in the title too when there's more than one.

A report is too long for a phone's notification or a voice assistant, so it needs
[Supernotify](https://supernotify.rhizomatics.org.uk), and goes by e-mail unless you choose otherwise. Without Supernotify it isn't sent, and its section of *Global Settings* only says Supernotify is needed to switch it on.

Find it in the *Frigate GenAI Periodic Report* section of *Global Settings*:

| Setting | Default | What it does |
|---------|---------|--------------|
| Send a report | Automatic | *Automatic* sends it once Frigate makes review summaries, `review.genai`, for any camera, or a review summary came over MQTT in the hours summarised. *On* always tries, and *Off* never does |
| How often | Once a day | Every 1, 2, 3, 4, 6, 8 or 12 hours, or once a day. Each report covers the hours since the one before, up to the hour it's sent in |
| Starting at | 00:05 | When the first of the day is sent, and the others every so many hours from it |
| Only when there's a concern | Off | Only send it when GenAI gave one of the reviews in those hours a threat level of suspicious or critical, or noted other concerns |
| Retries | 3 | How many more times Frigate is asked for a report it failed to write, a quarter of an hour apart |
| Deliveries | Supernotify's e-mail delivery | Choose others to send it by instead, such as Telegram. Left empty, it goes by Supernotify's e-mail delivery, the one called `email` if there's more than one, such as one for HTML too, so it's only sent once, and isn't sent at all if Supernotify has none, which Global Settings warns of when saved |

Frigate is asked for the report every time it's due, whatever reviews came over MQTT. Whether it's then sent, with *Only when there's a concern* on, is read from the threat level and other concerns Frigate's GenAI already gave each review in those hours, counting a review that began before them and went on into them, as Frigate's report does, but not one still going on. When nothing in those hours was of concern, Frigate writes no report, and with *Only when there's a concern* off, a single line saying so is sent instead, in Home Assistant's language. Each report goes at `medium` priority, and rules apply to it as to
any other notification.

When Frigate fails to write a report, by an error or by answering without one, it's asked again a quarter of an hour later, as many times as *Retries* is set to. If it still fails, a notification takes the report's place, by the same deliveries, and is sent even with *Only when there's a concern* on, since a missing report can't say there was nothing
to worry about. It says why as far as can be told, such as Frigate taking more than the 60 seconds the Frigate integration waits for it, or answering with an error, and links to Home Assistant's logs, the Frigate integration's page, to download its diagnostics, and Frigate's own [GenAI troubleshooting](https://docs.frigate.video/configuration/genai/genai_config#how-do-i-debug-genai-issues).
Frigate's own logs usually say most, since that's where its GenAI provider's errors go.

### Two Ways to Use It

**A daily account, always sent.** Leave *How often* at once a day and *Only when there's a concern* off, and choose an e-mail delivery. Every morning there's a report of the day before, worrying or not, to read when convenient.
Choose a later *Starting at* to have it arrive later in the morning, such as 08:30, and each report then covers 08:00 to 08:00.

| How often | Starting at | Only when there's a concern | Deliveries |
|-----------|-------------|-----------------------------|------------|
| Once a day | 00:05 | Off | `email` |

**A regular check that only speaks up when needed.** Set *How often* to every 4 hours, say, and switch on *Only when there's a concern*, with a delivery that's seen sooner than e-mail, such as Telegram. Most of the time nothing is sent, and when something suspicious was seen, the report puts it in the context of everything else in those hours, such as a delivery van on another camera at the same time.

| How often | Starting at | Only when there's a concern | Deliveries |
|-----------|-------------|-----------------------------|------------|
| Every 4 hours | 00:05 | On | `telegram` |

Only one of these can be set at a time. The review's own notification already says when GenAI finds something suspicious as it happens, so the regular check suits keeping a record that's easier to read, or being told by a delivery the review notifications don't go to.

!!! tip "Keeping the reports in a file"
    To keep each report on Home Assistant's file system, as well as or instead of e-mailing it, set up the [File](https://www.home-assistant.io/integrations/file/#notifications) integration's notifications, which give a notify entity that adds each message to a file. Supernotify supports notify entities directly, so make a delivery for it, and choose that delivery in *Deliveries*, with the e-mail delivery too if both are wanted.

!!! note "Your GenAI provider"
    Every report is written by the GenAI provider Frigate is set up with, as each review's own summary is, so it's subject to whatever that provider charges or limits, and a report every hour or two asks for more of them than one a day. See Frigate's [GenAI configuration](https://docs.frigate.video/configuration/genai/genai_config) and [review summaries](https://docs.frigate.video/configuration/genai/genai_review). A report Frigate can't write is logged as a warning, and nothing is sent. If reports are missing, see Frigate's [How do I debug GenAI issues?](https://docs.frigate.video/configuration/genai/genai_config#how-do-i-debug-genai-issues).

!!! tip "Reports in your own language"
    Frigate writes its summaries in English unless its `review.genai.preferred_language` is set, such as to `Spanish`, which applies both to each review's summary and to these reports of the hours before. See Frigate's [Preferred Language](https://docs.frigate.video/configuration/genai/genai_review/#preferred-language).

### Moving From an Automation

An automation that calls `frigate.review_summarize` each night and sends what it answers can be switched off once the report is set up, with its deliveries chosen, or the report will be sent twice.

## Rules

Rules change how any notification is sent, by what its message says, whether it's a summary or a description, or the
title, such as "Person detected at Barn Door", of a notification with nothing more to say. They're added under *Global Settings*, on the integration's page, with *Add rule*.

Each rule looks for some text in the message, ignoring case, by *Starts with*, *Contains* or a *Regular expression*,
and can then do any of these:

- send at a chosen priority
- silence the notification, so it's not sent at all
- apply Supernotify scenarios
- remove the text it matched from the message, such as a risk level at its start

Every rule that matches applies, so their order doesn't matter. Silence wins over everything else, the most urgent
priority of those that match is used, and their scenarios are combined. A rule can raise a summary's priority, but
never lower it below what its threat level gives.

With *Sound only the first* on, a description or summary whose priority a rule chose sounds, even at the review's
own priority or below, so HIGH RISK sounds at `high` on an alert. One no rule matches replaces the notification
silently, as does one whose rule only matched the headline.

### Rules for the Suggested Prompt

| Name | Match | Text | Does |
|------|-------|------|------|
| Critical risk | Regular expression | `^critical risk\W*` | Priority critical, remove the text matched |
| High risk | Regular expression | `^high risk\W*` | Priority high, remove the text matched |
| Medium risk | Regular expression | `^medium risk\W*` | Priority medium, remove the text matched |
| No or low risk | Regular expression | `^(no\|low) risk\b` | Silence |
| Unclear | Regular expression | `^(unclear\|unknown\|uncertain)\b` | Silence |

The `\W*` takes whatever the model puts after the risk level, a full stop, a colon or a space, so "MEDIUM RISK. A
person in green..." is sent at `medium` as "A person in green...".

A prompt for a particular object, in Frigate's `object_prompts`, can start its own way, and have its own rule. For
birds, say:

| Name | Match | Text | Does |
|------|-------|------|------|
| Birds | Starts with | `bird identified` | Priority minimum, remove the text matched |

## Moving From an Automation

An automation on `frigate/tracked_object_update` that reads the risk level with a template can be replaced by the
rules above. Switch it off once they're in place, or each description will be notified twice.

Check its regular expression if it has one: `(\w+)\s+RISK\s+` doesn't match "MEDIUM RISK." or "MEDIUM RISK:", since
it needs a space straight after `RISK`, so every description it sends goes at the same priority.
