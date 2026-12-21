from __future__ import annotations

from homeassistant import config_entries
from homeassistant.const import CONF_TYPE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.camera_autonotify.config_flow import (
    CameraAutoNotifyConfigFlow,
    PlateCategorySubentryFlow,
    RuleSubentryFlow,
)
from custom_components.camera_autonotify.const import (
    DOMAIN,
    SUBENTRY_RULE,
    TYPE_DISCOVERY,
)
from custom_components.camera_autonotify.notifier import notification_rules
from custom_components.camera_autonotify.supernotify_api import deliveries_by_transport
from tests.ha_testing import MockConfigEntry

from .conftest import add_frigate, english, mock_supernotify


async def test_discovery_entry_created(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["description_placeholders"] == {
        "supernotify": english("supernotify_missing"),
        "found": english("cameras_none"),
        "proxy": "",
    }

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_TYPE: TYPE_DISCOVERY}
    # everything as it comes: each source's finds offered as discovered, as Home Assistant does, and not zones
    assert result["options"] == {}


async def test_cameras_offered_by_default(hass: HomeAssistant):
    add_frigate(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    await hass.config_entries.flow.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert [e.data.get(CONF_TYPE) for e in hass.config_entries.async_entries(DOMAIN)] == [TYPE_DISCOVERY]
    offered = [f for f in hass.config_entries.flow.async_progress_by_handler(DOMAIN) if f["step_id"] == "confirm"]
    assert len(offered) == 2


async def test_supernotify_present(hass: HomeAssistant):
    mock_supernotify(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert (result.get("description_placeholders") or {}).get("supernotify") == english("supernotify_present")


async def test_cameras_found_listed(hass: HomeAssistant):
    add_frigate(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert (result.get("description_placeholders") or {}).get("found") == "Cameras found:\n\n- Driveway\n- Courtyard"


async def test_only_one_discovery_entry(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    # adding again is for any camera found and not yet added, of which there's none
    assert result["reason"] == "nothing_to_add"


async def test_deliveries_by_transport(hass: HomeAssistant):
    mock_supernotify(hass)
    hass.states.async_set("switch.supernotify_delivery_chimes", "on", {"name": "chimes", "transport": "chime"})
    assert await deliveries_by_transport(hass) == {
        "chime": ["chimes"],
        "mobile_push": ["mobile_push", "phones"],
        "email": ["email"],
    }


async def test_proxy_warnings(hass: HomeAssistant):
    add_frigate(hass, title="House", options={"notification_proxy_enable": False})
    add_frigate(
        hass, cameras={}, entry_id="02FRIGATE", title="Barn", options={"notification_proxy_expire_after_seconds": 60}
    )
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert (result.get("description_placeholders") or {}).get("proxy") == (
        f"\n\n{english('proxy_off', server='House')}\n\n{english('proxy_expires', server='Barn', seconds=60)}"
    )


async def discovery_entry(hass: HomeAssistant) -> config_entries.ConfigEntry:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    return result["result"]


async def test_rule_added(hass: HomeAssistant):
    mock_supernotify(hass)
    entry = await discovery_entry(hass)
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_RULE), context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["data_schema"] is not None
    scenarios = next(value for key, value in result["data_schema"].schema.items() if str(key) == "scenarios")
    assert [option["value"] for option in scenarios.config["options"]] == ["high_alert", "noisy"]
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "name": "High risk",
            "match": "regex",
            "pattern": r"^high risk\W*",
            "priority": "high",
            "silence": False,
            "remove": True,
            "scenarios": ["high_alert"],
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (subentry,) = entry.subentries.values()
    assert subentry.title == "High risk"
    assert dict(subentry.data) == {
        "match": "regex",
        "pattern": r"^high risk\W*",
        "priority": "high",
        "silence": False,
        "remove": True,
        "scenarios": ["high_alert"],
    }
    assert [rule.name for rule in notification_rules(hass)] == ["High risk"]


async def test_rule_pattern_checked(hass: HomeAssistant):
    entry = await discovery_entry(hass)
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_RULE), context={"source": config_entries.SOURCE_USER}
    )
    # no scenarios to choose from without Supernotify
    assert result["data_schema"] is not None
    assert not any(str(key) == "scenarios" for key in result["data_schema"].schema)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": "Bad", "match": "regex", "pattern": "(risk", "silence": True, "remove": False}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"pattern": "invalid_pattern"}
    # the same text is fine to look for as it is
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": " ", "match": "contains", "pattern": "(risk", "silence": True, "remove": False}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (subentry,) = entry.subentries.values()
    assert subentry.title == "(risk"


async def test_rule_changed(hass: HomeAssistant):
    entry = await discovery_entry(hass)
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_RULE), context={"source": config_entries.SOURCE_USER}
    )
    await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {"name": "Birds", "match": "starts_with", "pattern": "bird", "silence": True, "remove": False},
    )
    (subentry,) = entry.subentries.values()
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_RULE),
        context={"source": config_entries.SOURCE_RECONFIGURE, "subentry_id": subentry.subentry_id},
    )
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "name": "Birds",
            "match": "starts_with",
            "pattern": "bird identified",
            "priority": "minimum",
            "silence": False,
            "remove": True,
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    (subentry,) = entry.subentries.values()
    assert dict(subentry.data) == {
        "match": "starts_with",
        "pattern": "bird identified",
        "priority": "minimum",
        "silence": False,
        "remove": True,
    }


async def test_rules_only_on_discovery_entry(hass: HomeAssistant):
    entry = await discovery_entry(hass)
    assert CameraAutoNotifyConfigFlow.async_get_supported_subentry_types(entry) == {
        SUBENTRY_RULE: RuleSubentryFlow,
        "plate_category": PlateCategorySubentryFlow,
    }
    camera = MockConfigEntry(domain=DOMAIN, data={CONF_TYPE: "camera"})
    assert CameraAutoNotifyConfigFlow.async_get_supported_subentry_types(camera) == {}
