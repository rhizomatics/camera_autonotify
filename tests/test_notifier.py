from __future__ import annotations

from contextlib import AbstractContextManager
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.const import CONF_DEVICE_ID, CONF_TYPE
from homeassistant.core import Context, HomeAssistant, ServiceCall
from homeassistant.core_config import async_process_ha_core_config
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import IntegrationNotLoaded

from custom_components.camera_autonotify.const import (
    CONF_CUSTOM_TARGET,
    CONF_DELIVERIES,
    CONF_GENAI_IMAGE,
    CONF_IMAGE,
    CONF_SOURCE_ENTRY_ID,
    CONF_SOURCE_NAME,
    CONF_TARGET,
    CONF_TARGETS,
    DOMAIN,
    SUBENTRY_RULE,
    TYPE_CAMERA,
    TYPE_DISCOVERY,
    TYPE_ZONE,
)
from custom_components.camera_autonotify.notifier import Notifier, async_notify_message, notification_rules
from custom_components.camera_autonotify.supernotify_api import fallback_urls, media_list, parsed_version, takes_source
from custom_components.camera_autonotify.tracker import Decision, Description, Event, Reason, Review, Summary
from tests.ha_testing import MockConfigEntry, async_mock_service

from .conftest import FRIGATE_ENTRY_ID, add_frigate, mock_supernotify

BASE = "https://example.ui.nabu.casa"
DETECTION = "1792602227.86265-dyoaxn"
SUPERNOTIFY_API = "custom_components.camera_autonotify.supernotify_api"
REVIEW_ID = "1792602227.99407-wz2vj1"


def decision(
    reason: Reason = Reason.NEW,
    previous: int = 0,
    silent: bool = False,
    severity: str = "alert",
    zones: tuple[str, ...] = ("Barn_Door",),
    camera: str = "courtyard",
    detections: tuple[str, ...] = (DETECTION,),
) -> Decision:
    review = Review(REVIEW_ID, camera, severity, ("person",), (), zones, detections, ended=reason is Reason.FINAL)
    return Decision(review, reason, previous, silent)


def notifier(
    hass: HomeAssistant, kind: str = TYPE_CAMERA, title: str = "Courtyard", options: dict[str, Any] | None = None
) -> Notifier:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=title,
        entry_id=ENTRY_ID,
        data={CONF_DEVICE_ID: "x", CONF_TYPE: kind, CONF_SOURCE_ENTRY_ID: FRIGATE_ENTRY_ID, CONF_SOURCE_NAME: "x"},
        options=options or {},
    )
    entry.add_to_hass(hass)
    return Notifier(hass, entry)


ENTRY_ID = "camera_entry"


@pytest.fixture
async def external_url(hass: HomeAssistant) -> None:
    await async_process_ha_core_config(hass, {"external_url": BASE})


async def test_new_alert(hass: HomeAssistant, external_url: None):
    add_frigate(hass)
    calls = mock_supernotify(hass)
    await notifier(hass).async_notify(decision(), Context())
    assert len(calls) == 1
    assert calls[0].data == {
        "title": "Person detected at Barn Door",
        "message": "",
        "spoken_message": "Person detected at Barn Door",
        "priority": "high",
        "extra_data": {"mobile_push_notification_tag": f"frigate_{REVIEW_ID}", "group": "frigate_courtyard"},
        "media": {
            "camera_entity_id": "camera.courtyard",
            # the snapshot with the object's box, to begin with
            "snapshot_url": f"{BASE}/api/frigate/notifications/{DETECTION}/snapshot.jpg?bbox=1",
        },
        "actions": [
            {"level": "notification", "uri": f"{BASE}/api/frigate/notifications/{DETECTION}/courtyard/master.m3u8"},
            {
                "action": "URI",
                "title": "View snapshot",
                "uri": f"{BASE}/api/frigate/notifications/{DETECTION}/snapshot.jpg",
            },
            # the actions of the global settings, to begin with, of those Frigate can do here
            {"action": f"CAMERA_AUTONOTIFY_KEEP|{ENTRY_ID}|{DETECTION}", "title": "Keep clip"},
            {"action": f"CAMERA_AUTONOTIFY_SEEN|{ENTRY_ID}|{REVIEW_ID}", "title": "Mark reviewed"},
        ],
    }


@pytest.mark.parametrize(
    ("severity", "silent", "priority"),
    [("alert", False, "high"), ("detection", False, "medium"), ("alert", True, "low"), ("detection", True, "low")],
)
async def test_priority(hass: HomeAssistant, severity: str, silent: bool, priority: str):
    assert notifier(hass).supernotify_data(decision(severity=severity, silent=silent))["priority"] == priority


@pytest.mark.parametrize(
    ("kind", "zones", "reason", "title"),
    [
        (TYPE_CAMERA, (), Reason.NEW, "Person detected at Courtyard"),
        (TYPE_CAMERA, ("Barn_Door", "Back_Door"), Reason.NEW, "Person detected at Barn Door, Back Door"),
        (TYPE_CAMERA, ("Barn_Door",), Reason.FINAL, "Person detected at Barn Door, now ended"),
        (TYPE_ZONE, ("Pend",), Reason.NEW, "Person detected at Courtyard"),
    ],
)
async def test_title(hass: HomeAssistant, kind: str, zones: tuple[str, ...], reason: Reason, title: str):
    built = notifier(hass, kind)
    assert built.title(decision(reason=reason, zones=zones)) == title
    assert built.message(decision(reason=reason, zones=zones)) == ""


async def test_links_to_its_own_server(hass: HomeAssistant, external_url: None):
    add_frigate(hass, client_id="house")
    add_frigate(hass, cameras={}, entry_id="02FRIGATE", client_id="barn")
    data = notifier(hass).supernotify_data(decision())
    assert data["media"]["snapshot_url"] == f"{BASE}/api/frigate/house/notifications/{DETECTION}/snapshot.jpg?bbox=1"
    assert data["actions"][0]["uri"] == f"{BASE}/api/frigate/house/notifications/{DETECTION}/courtyard/master.m3u8"


async def test_no_links_without_a_url(hass: HomeAssistant):
    add_frigate(hass)
    data = notifier(hass).supernotify_data(decision())
    assert data["media"] == {"camera_entity_id": "camera.courtyard"}
    # only the actions, which need no link
    assert all("uri" not in action for action in data["actions"])


async def test_no_media_without_camera_or_detection(hass: HomeAssistant, external_url: None):
    data = notifier(hass).supernotify_data(decision(detections=()))
    assert "media" not in data
    # only seen, the others needing a detection
    assert [action["title"] for action in data["actions"]] == ["Mark reviewed"]


async def test_deliveries_and_targets(hass: HomeAssistant):
    data = notifier(
        hass,
        options={
            CONF_DELIVERIES: ["mobile_push"],
            CONF_TARGET: {"entity_id": ["person.jeff"]},
            CONF_CUSTOM_TARGET: ["x@y.z"],
        },
    ).supernotify_data(decision())
    assert data["delivery"] == ["mobile_push"]
    assert data["delivery_selection"] == "explicit"
    assert data[CONF_TARGET] == {"entity_id": ["person.jeff"]}
    assert data[CONF_CUSTOM_TARGET] == ["x@y.z"]


async def test_supernotify_failure_logged(hass: HomeAssistant, caplog: pytest.LogCaptureFixture):
    mock_supernotify(hass)

    async def fail(call: ServiceCall) -> None:
        raise HomeAssistantError("down")

    hass.services.async_register("supernotify", "notify", fail)
    await notifier(hass).async_notify(decision(), Context())
    assert "Supernotify notification failed for Courtyard" in caplog.text


def add_phone(hass: HomeAssistant, name: str = "jeffs_iphone") -> str:
    return er.async_get(hass).async_get_or_create("notify", "mobile_app", name, suggested_object_id=name).entity_id


async def test_without_supernotify_every_phone_told(hass: HomeAssistant):
    phone = add_phone(hass)
    calls = async_mock_service(hass, "notify", "send_message")
    await notifier(hass).async_notify(decision(), Context())
    assert len(calls) == 1
    assert calls[0].data == {"entity_id": [phone], "title": "Person detected at Barn Door", "message": ""}


async def test_without_supernotify_targets_chosen(hass: HomeAssistant):
    add_phone(hass)
    calls = async_mock_service(hass, "notify", "send_message")
    await notifier(hass, options={CONF_TARGETS: ["notify.kitchen"]}).async_notify(decision(), Context())
    assert calls[0].data["entity_id"] == ["notify.kitchen"]


async def test_without_supernotify_no_updates(hass: HomeAssistant):
    add_phone(hass)
    calls = async_mock_service(hass, "notify", "send_message")
    await notifier(hass).async_notify(decision(reason=Reason.LABEL, previous=1), Context())
    assert calls == []


async def test_without_supernotify_nobody_to_tell(hass: HomeAssistant, caplog: pytest.LogCaptureFixture):
    calls = async_mock_service(hass, "notify", "send_message")
    await notifier(hass).async_notify(decision(), Context())
    assert calls == []
    assert "Nothing to notify for Courtyard" in caplog.text


async def test_without_supernotify_failure_logged(hass: HomeAssistant, caplog: pytest.LogCaptureFixture):
    add_phone(hass)

    async def fail(call: ServiceCall) -> None:
        raise HomeAssistantError("down")

    hass.services.async_register("notify", "send_message", fail)
    await notifier(hass).async_notify(decision(), Context())
    assert "Notification failed for Courtyard" in caplog.text


def summarised(level: int, concerns: tuple[str, ...] = (), previous: int = 1, silent: bool = True) -> Decision:
    review = Review(
        REVIEW_ID,
        "courtyard",
        "alert",
        ("person",),
        (),
        ("Barn_Door",),
        (DETECTION,),
        ended=True,
        summary=Summary("A person entering a barn", "A person walks to the barn.", level, concerns),
    )
    return Decision(review, Reason.SUMMARY, previous, silent)


def described(text: str, severity: str = "alert", silent: bool = True, tag_id: str | None = None) -> Decision:
    review = Review(REVIEW_ID, "courtyard", severity, ("person",), (), (), (DETECTION,), ended=True)
    return Decision(review, Reason.DESCRIPTION, 1, silent, description=text, described_id="object-1", tag_id=tag_id)


def add_rules(hass: HomeAssistant, *rules: dict[str, Any]) -> None:
    """The discovery entry, with a subentry for each rule"""
    MockConfigEntry(
        domain=DOMAIN,
        data={CONF_TYPE: TYPE_DISCOVERY},
        subentries_data=[
            ConfigSubentryData(
                data={k: v for k, v in rule.items() if k != "name"},
                subentry_type=SUBENTRY_RULE,
                title=rule["name"],
                unique_id=None,
            )
            for rule in rules
        ],
    ).add_to_hass(hass)


@pytest.mark.parametrize(
    ("level", "priority"),
    # silent updates sound again once a summary is suspicious or worse
    [(0, "low"), (1, "high"), (2, "critical")],
)
async def test_summary(hass: HomeAssistant, level: int, priority: str):
    data = notifier(hass).supernotify_data(summarised(level, ("visitors entering barn",)))
    assert data["title"] == "A person entering a barn"
    assert data["message"] == "A person walks to the barn. (visitors entering barn)"
    assert data["priority"] == priority
    assert data["extra_data"]["mobile_push_notification_tag"] == f"frigate_{REVIEW_ID}"


async def test_summary_priorities_chosen(hass: HomeAssistant):
    options = {"priority_normal": "minimum", "priority_suspicious": "critical"}
    assert notifier(hass, options=options).supernotify_data(summarised(1))["priority"] == "critical"
    # sounding, without alert once
    assert notifier(hass, options=options).supernotify_data(summarised(0, silent=False))["priority"] == "minimum"
    assert notifier(hass).supernotify_data(summarised(0, silent=False))["priority"] == "medium"
    # a threat level beyond those known taken as the highest
    assert notifier(hass).supernotify_data(summarised(5))["priority"] == "critical"


async def test_summary_raised_by_rule_only(hass: HomeAssistant):
    add_rules(
        hass,
        {"name": "barn", "match": "contains", "pattern": "barn", "priority": "critical"},
        {"name": "person", "match": "contains", "pattern": "person", "priority": "minimum"},
    )
    assert notifier(hass).supernotify_data(summarised(1))["priority"] == "critical"


async def test_summary_not_lowered_by_rule(hass: HomeAssistant):
    add_rules(hass, {"name": "person", "match": "contains", "pattern": "person", "priority": "minimum"})
    assert notifier(hass).supernotify_data(summarised(1))["priority"] == "high"


async def test_description_ruled(hass: HomeAssistant):
    add_rules(
        hass,
        {"name": "High risk", "match": "regex", "pattern": r"^high risk\W*", "priority": "critical", "remove": True},
        {"name": "Scenario", "match": "contains", "pattern": "hoodies", "scenarios": ["high_alert", "noisy"]},
    )
    data = notifier(hass).supernotify_data(described("HIGH RISK. Two men in hoodies are in the courtyard."))
    assert data["title"] == "Person detected at Courtyard"
    assert data["message"] == "Two men in hoodies are in the courtyard."
    # raised above the alert's own, so it sounds despite alert once
    assert data["priority"] == "critical"
    assert data["apply_scenarios"] == ["high_alert", "noisy"]


@pytest.mark.parametrize(
    ("severity", "rule", "priority"),
    [
        # a rule at the alert's own priority still sounds the update
        ("alert", "high", "high"),
        # and one below it, as the suggested Medium risk rule
        ("alert", "medium", "medium"),
        ("detection", "medium", "medium"),
        ("detection", "high", "high"),
        ("alert", "minimum", "minimum"),
    ],
)
async def test_description_ruled_sounds_despite_alert_once(
    hass: HomeAssistant, severity: str, rule: str, priority: str
):
    """A HIGH RISK description on an alert was sent at `low`, alert once leaving it silent, the rule's `high` being
    no higher than the alert's own"""
    add_rules(hass, {"name": "Risk", "match": "regex", "pattern": r"^\w+ risk\W*", "priority": rule, "remove": True})
    data = notifier(hass).supernotify_data(described("HIGH RISK. A person at the car.", severity=severity))
    assert data["priority"] == priority


async def test_summary_ruled_sounds_despite_alert_once(hass: HomeAssistant):
    add_rules(hass, {"name": "Barn", "match": "contains", "pattern": "barn", "priority": "high"})
    assert notifier(hass).supernotify_data(summarised(0))["priority"] == "high"


async def test_summary_rule_below_threat_level_stays_silent(hass: HomeAssistant):
    """A rule that doesn't choose the priority, a summary never going below its threat level's, doesn't sound it"""
    add_rules(hass, {"name": "Barn", "match": "contains", "pattern": "barn", "priority": "minimum"})
    assert notifier(hass).supernotify_data(summarised(0))["priority"] == "low"


async def test_headline_rule_leaves_updates_silent(hass: HomeAssistant):
    """A rule matching the headline, which every update has, doesn't sound each update"""
    add_rules(hass, {"name": "Barn", "match": "contains", "pattern": "barn", "priority": "high"})
    data = notifier(hass).supernotify_data(decision(reason=Reason.ZONE, previous=1, silent=True))
    assert data["priority"] == "low"


async def test_headline_ruled_without_message(hass: HomeAssistant):
    """With no message, rules read the title"""
    add_rules(
        hass,
        {"name": "Barn", "match": "contains", "pattern": "barn", "priority": "critical"},
        {"name": "Detected", "match": "regex", "pattern": r"\s+detected\b", "remove": True},
    )
    data = notifier(hass).supernotify_data(decision(severity="detection"))
    assert data["title"] == "Person at Barn Door"
    assert data["message"] == ""
    assert data["priority"] == "critical"


async def test_headline_silenced(hass: HomeAssistant):
    add_rules(hass, {"name": "Barn", "match": "contains", "pattern": "barn door", "silence": True})
    calls = mock_supernotify(hass)
    await notifier(hass).async_notify(decision(), Context())
    assert calls == []


async def test_description_unruled_stays_silent(hass: HomeAssistant):
    data = notifier(hass).supernotify_data(described("A person is walking"))
    assert data["message"] == "A person is walking"
    assert data["priority"] == "low"
    assert "apply_scenarios" not in data


async def test_description_rule_below_own_priority(hass: HomeAssistant):
    """A rule sets the priority of a description, even below the review's own"""
    add_rules(hass, {"name": "Birds", "match": "starts_with", "pattern": "bird identified", "priority": "minimum"})
    data = notifier(hass).supernotify_data(described("BIRD IDENTIFIED blackbird", silent=False))
    assert data["priority"] == "minimum"


async def test_description_by_itself_tagged_by_object(hass: HomeAssistant, external_url: None):
    add_frigate(hass)
    data = notifier(hass).supernotify_data(described("A person", tag_id="object-1"))
    assert data["extra_data"]["mobile_push_notification_tag"] == "frigate_object-1"
    # the snapshot of the object described
    assert data["media"]["snapshot_url"] == f"{BASE}/api/frigate/notifications/object-1/snapshot.jpg?bbox=1"


async def test_silenced(hass: HomeAssistant):
    add_rules(hass, {"name": "No risk", "match": "regex", "pattern": r"^(no|low) risk\b", "silence": True})
    calls = mock_supernotify(hass)
    await notifier(hass).async_notify(described("NO RISK. Wendy in the barn."), Context())
    await notifier(hass).async_notify(described("LOW RISK. A van."), Context())
    assert calls == []
    await notifier(hass).async_notify(described("MEDIUM RISK. A van."), Context())
    assert len(calls) == 1


async def test_silenced_without_supernotify(hass: HomeAssistant):
    add_rules(hass, {"name": "No risk", "match": "starts_with", "pattern": "no risk", "silence": True})
    calls = async_mock_service(hass, "notify", "send_message")
    options = {CONF_TARGETS: ["notify.phone"]}
    first = Decision(
        Review(REVIEW_ID, "courtyard", "alert", (), (), (), (), ended=False), Reason.NEW, 0, False, "NO RISK"
    )
    await notifier(hass, options=options).async_notify(first, Context())
    assert calls == []


async def test_unusable_rule_left_out(hass: HomeAssistant):
    add_rules(hass, {"name": "bad", "match": "regex", "pattern": "(", "silence": True})
    assert notification_rules(hass) == []
    assert notifier(hass).ruled(described("Anything"))[1].silence is False


@pytest.mark.parametrize(
    ("record", "reason", "previous", "image"),
    [
        # the first notification, before Frigate may have any frames of the event
        (True, Reason.NEW, 0, "snapshot.jpg?bbox=1"),
        # an update, or the last when it's over, by when it has
        (True, Reason.NEW, 1, "event_preview.gif"),
        (True, Reason.FINAL, 2, "event_preview.gif"),
        # never for a camera Frigate doesn't record, having no frames to make it from
        (False, Reason.NEW, 1, "snapshot.jpg?bbox=1"),
        (False, Reason.FINAL, 2, "snapshot.jpg?bbox=1"),
    ],
)
async def test_preview_falls_back_to_snapshot(
    hass: HomeAssistant, external_url: None, record: bool, reason: Reason, previous: int, image: str
):
    add_frigate(hass, record=record)
    data = notifier(hass, options={CONF_IMAGE: "preview"}).supernotify_data(decision(reason, previous))
    assert data["media"]["snapshot_url"] == f"{BASE}/api/frigate/notifications/{DETECTION}/{image}"
    # the GIF attached as it comes, not redrawn to its first frame
    assert data["media"].get("reprocess") == ("never" if image.endswith(".gif") else None)


async def test_preview_without_frigate_config(hass: HomeAssistant, external_url: None):
    """Frigate's config not read yet, so not known to record"""
    data = notifier(hass, options={CONF_IMAGE: "preview"}).supernotify_data(decision(Reason.NEW, 1))
    assert data["media"]["snapshot_url"].endswith("/snapshot.jpg?bbox=1")


def global_image(hass: HomeAssistant, image: str) -> None:
    MockConfigEntry(domain=DOMAIN, data={CONF_TYPE: TYPE_DISCOVERY}, options={CONF_GENAI_IMAGE: image}).add_to_hass(
        hass
    )


@pytest.mark.parametrize("reason", [Reason.SUMMARY, Reason.DESCRIPTION])
async def test_genai_preview_to_begin_with(hass: HomeAssistant, reason: Reason):
    """What GenAI adds shows the animated preview, even as the first notification, GenAI only adding to an event
    Frigate has frames of, while the review itself has the snapshot with its box"""
    add_frigate(hass, record=True)
    assert notifier(hass).image(decision(reason)) == "preview"
    assert notifier(hass).image(decision(Reason.NEW)) == "snapshot_box"


async def test_genai_falls_back_to_own_image(hass: HomeAssistant):
    """Without recordings, the camera's own image, as chosen"""
    add_frigate(hass, record=False)
    assert notifier(hass).image(decision(Reason.SUMMARY)) == "snapshot_box"
    assert notifier(hass, options={CONF_IMAGE: "thumbnail"}).image(decision(Reason.SUMMARY)) == "thumbnail"
    assert notifier(hass, options={CONF_IMAGE: "preview"}).image(decision(Reason.SUMMARY)) == "snapshot_box"


async def test_genai_image_global_then_camera(hass: HomeAssistant):
    add_frigate(hass, record=True)
    global_image(hass, "snapshot_crop")
    assert notifier(hass).image(decision(Reason.SUMMARY)) == "snapshot_crop"
    assert notifier(hass, options={CONF_GENAI_IMAGE: "global"}).image(decision(Reason.SUMMARY)) == "snapshot_crop"
    assert notifier(hass, options={CONF_GENAI_IMAGE: "preview"}).image(decision(Reason.SUMMARY)) == "preview"
    # the camera's choice for what GenAI adds leaves its other notifications as they are
    assert notifier(hass, options={CONF_GENAI_IMAGE: "thumbnail"}).image(decision(Reason.NEW)) == "snapshot_box"


@pytest.mark.parametrize(
    ("version", "parsed"),
    [("2.19.0b3", (2, 19, 0)), ("2.19.0-beta3", (2, 19, 0)), ("v2.18", (2, 18, 0)), ("dev", None), (None, None)],
)
def test_parsed_version(version: str | None, parsed: tuple[int, int, int] | None):
    assert parsed_version(version) == parsed


def loaded_supernotify(version: str | None) -> AbstractContextManager[object]:
    """Supernotify as loaded, at the version given, or not loaded at all"""
    if version is None:
        return patch(f"{SUPERNOTIFY_API}.async_get_loaded_integration", side_effect=IntegrationNotLoaded("supernotify"))
    return patch(f"{SUPERNOTIFY_API}.async_get_loaded_integration", return_value=SimpleNamespace(version=version))


@pytest.mark.parametrize(
    ("version", "fallback"), [("2.19.0b3", True), ("2.20.1", True), ("2.18.4", False), (None, False)]
)
async def test_fallback_urls_from_supernotify_2_19(hass: HomeAssistant, version: str | None, fallback: bool):
    """Its betas included, which are what's tested before it's released"""
    with loaded_supernotify(version):
        assert fallback_urls(hass) is fallback


@pytest.mark.parametrize(
    ("version", "taken"), [("2.20.0-beta1", True), ("2.21.0", True), ("2.19.1", False), (None, False)]
)
async def test_media_list_from_supernotify_2_20(hass: HomeAssistant, version: str | None, taken: bool):
    with loaded_supernotify(version):
        assert media_list(hass) is taken


async def test_preview_with_still_image_behind_it(hass: HomeAssistant, external_url: None):
    """Tried in order, the GIF not redrawn, and the still image, as chosen for the camera, as usual"""
    add_frigate(hass, record=True)
    data = notifier(hass, options={CONF_IMAGE: "preview"}).supernotify_data(decision(Reason.NEW, 1), fallback=True)
    notifications = f"{BASE}/api/frigate/notifications/{DETECTION}"
    assert data["media"]["snapshot_url"] == [
        {"url": f"{notifications}/event_preview.gif", "reprocess": "never"},
        f"{notifications}/snapshot.jpg?bbox=1",
    ]
    assert "reprocess" not in data["media"]
    assert data["media"]["help_url"] == f"/config/integrations/integration/camera_autonotify#config_entry={ENTRY_ID}"


async def test_genai_preview_falls_back_to_cameras_own_image(hass: HomeAssistant, external_url: None):
    add_frigate(hass, record=True)
    data = notifier(hass, options={CONF_IMAGE: "thumbnail"}).supernotify_data(decision(Reason.SUMMARY), fallback=True)
    assert data["media"]["snapshot_url"][1].endswith("/thumbnail.jpg")


async def test_still_image_alone_with_help(hass: HomeAssistant, external_url: None):
    add_frigate(hass)
    data = notifier(hass).supernotify_data(decision(), fallback=True)
    assert data["media"]["snapshot_url"] == f"{BASE}/api/frigate/notifications/{DETECTION}/snapshot.jpg?bbox=1"
    assert data["media"]["help_url"].endswith(ENTRY_ID)


async def test_each_image_by_home_assistants_own_address_after_the_phones(hass: HomeAssistant):
    """For when Home Assistant can't reach itself at the address a phone uses, such as without hairpin NAT"""
    internal = "http://10.0.0.2:8123"
    await async_process_ha_core_config(hass, {"internal_url": internal, "external_url": BASE})
    add_frigate(hass, record=True)
    data = notifier(hass, options={CONF_IMAGE: "preview"}).supernotify_data(decision(Reason.NEW, 1), fallback=True)
    path = f"/api/frigate/notifications/{DETECTION}"
    assert data["media"]["snapshot_url"] == [
        {"url": f"{BASE}{path}/event_preview.gif", "reprocess": "never"},
        {"url": f"{internal}{path}/event_preview.gif", "reprocess": "never"},
        f"{BASE}{path}/snapshot.jpg?bbox=1",
        f"{internal}{path}/snapshot.jpg?bbox=1",
    ]
    # the button is for the phone, so never Home Assistant's own address
    assert data["actions"][1]["uri"] == f"{BASE}{path}/snapshot.jpg"


async def test_no_help_without_an_image(hass: HomeAssistant):
    """Nothing for Supernotify to fetch, without Home Assistant's address"""
    add_frigate(hass)
    assert "help_url" not in notifier(hass).supernotify_data(decision(), fallback=True)["media"]


async def test_sent_as_supernotify_takes_it(hass: HomeAssistant, external_url: None):
    add_frigate(hass, record=True)
    calls = mock_supernotify(hass)
    for version, expected in (("2.18.4", str), ("2.19.0b3", list)):
        with loaded_supernotify(version):
            await notifier(hass, options={CONF_IMAGE: "preview"}).async_notify(decision(Reason.NEW, 1), Context())
        assert isinstance(calls[-1].data["media"]["snapshot_url"], expected)


@pytest.mark.parametrize(("version", "taken"), [("2.22.0-beta1", True), ("2.21.0", False), (None, False)])
async def test_source_from_supernotify_2_22(hass: HomeAssistant, version: str | None, taken: bool):
    with loaded_supernotify(version):
        assert takes_source(hass) is taken


@pytest.mark.parametrize(
    ("given", "kind", "event_id"),
    [
        # a review, by its id
        (decision(), "review", REVIEW_ID),
        (summarised(1), "review", REVIEW_ID),
        # a description, by the object described
        (described("HIGH RISK. A person at the car."), "event", "object-1"),
        # an object Frigate hasn't reviewed, by its own id
        (
            Decision(Review.of_object(Description("object-2", "courtyard", "")), Reason.NEW, 0, False),
            "event",
            "object-2",
        ),
        # an object notified from its event, the review being slow, then the review taking over
        (
            Decision(
                Event("object-3", "courtyard", "car", None, (), ("Barn_Door",), False, False, False).review("alert"),
                Reason.NEW,
                0,
                False,
            ),
            "event",
            "object-3",
        ),
        (decision(reason=Reason.REVIEWED, previous=1), "review", REVIEW_ID),
    ],
)
async def test_source_of_frigate_notification(hass: HomeAssistant, given: Decision, kind: str, event_id: str):
    """The camera, this integration, and the exact event in Frigate, so a notification can be traced to it"""
    add_frigate(hass)
    with loaded_supernotify("2.22.0b1"):
        data = notifier(hass).supernotify_data(given)
    assert data["source"] == {
        "integration": DOMAIN,
        "entity_id": "camera.courtyard",
        "external_event": {"system": "frigate", "id": event_id, "type": kind},
    }


async def test_no_source_before_supernotify_2_22(hass: HomeAssistant):
    """An earlier Supernotify would refuse it"""
    add_frigate(hass)
    with loaded_supernotify("2.21.0"):
        assert "source" not in notifier(hass).supernotify_data(decision())


async def test_source_of_own_message(hass: HomeAssistant):
    """A notification of the integration's own, by its camera where it has one"""
    calls = mock_supernotify(hass)
    with loaded_supernotify("2.22.0"):
        await async_notify_message(hass, "Frigate is not responding", "Failed", "high", "tag")
        await async_notify_message(
            hass, "Face at Front", "", "high", "tag", extra={"media": {"camera_entity_id": "camera.front"}}
        )
    assert [call.data["source"] for call in calls] == [
        {"integration": DOMAIN},
        {"integration": DOMAIN, "entity_id": "camera.front"},
    ]
