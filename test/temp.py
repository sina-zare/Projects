
#!/usr/bin/env python3

from pyzabbix import ZabbixAPI

# from utility.configs import (
#     VNK_CUSTOMERZABBIX_URL,
#     VNK_CUSTOMERZABBIX_TOKEN,
#     ME_CUSTOMERZABBIX_URL,
#     ME_CUSTOMERZABBIX_TOKEN,
#     JIRA_TICKET_KEY,
#     JIRA_ABRI_VMNAME,
#     JIRA_ABRI_URL,
#     JIRA_ABRI_ACTION,
#)
#from utility.log.logger import get_logger

VNK_CUSTOMERZABBIX_URL="https://vnk-customerzabbix.abramad.com"
VNK_CUSTOMERZABBIX_TOKEN="xyz"
ME_CUSTOMERZABBIX_URL="https://me-customerzabbix.abramad.com"
ME_CUSTOMERZABBIX_TOKEN="38ba6687b00dbe82bd5132ca3ffb7f4d8039aa5a3c85570914e0db8e97adeeb9"
JIRA_TICKET_KEY='SVC-XYZ'
JIRA_ABRI_VMNAME='VRA-XYZ'
JIRA_ABRI_URL='https://xyz.rahkaran.ir/'
JIRA_ABRI_ACTION='DeleteMachine'
#ConnectMachine DisconnectMachine DeleteMachine
#logger = get_logger("utility.zabbix.orchestrator")


# =====================================================================
# ZABBIX CONFIGURATION
# =====================================================================

ZBX_TPL_LIST = [
    "Rahkaran-Abri-Tpl"
]

ZBX_HGRP_LIST = [
    "Rahkaran-Abri-Grp",
    "Support_Team"
]

ZBX_TAG_LIST = [
    {"tag": "Note", "value": ""},
    {"tag": "Owner", "value": "Support_Team"},
    {"tag": "__zbx_jira", "value": "1"},
]

ZBX_MACRO_LIST = [
    {"macro": "{$HOST.URL}", "value": JIRA_ABRI_URL}
]


# =====================================================================
# HELPER FUNCTIONS
# =====================================================================

def get_single_host(zapi, hostname, url):
    """Find exactly one host by its technical name."""

    hosts = zapi.host.get(
        filter={"host": hostname},
        output=["hostid", "host", "name", "status"]
    )

    if len(hosts) != 1:
        raise RuntimeError(
            f"Expected exactly one host '{hostname}', "
            f"found {len(hosts)} on {url}"
        )

    return hosts[0]


def get_template_ids(zapi, template_list):
    """Resolve template names to Zabbix template IDs."""

    template_ids = []

    for template_name in template_list:
        templates = zapi.template.get(
            filter={"host": template_name},
            output=["templateid", "host"]
        )

        if len(templates) != 1:
            raise RuntimeError(
                f"Expected exactly one template '{template_name}', "
                f"found {len(templates)}."
            )

        template_ids.append({
            "templateid": templates[0]["templateid"]
        })

    return template_ids


def get_host_group_ids(zapi, host_group_list):
    """Resolve host group names to Zabbix host group IDs."""

    host_group_ids = []

    for group_name in host_group_list:
        groups = zapi.hostgroup.get(
            filter={"name": group_name},
            output=["groupid", "name"]
        )

        if len(groups) != 1:
            raise RuntimeError(
                f"Expected exactly one host group '{group_name}', "
                f"found {len(groups)}."
            )

        host_group_ids.append({
            "groupid": groups[0]["groupid"]
        })

    return host_group_ids


# =====================================================================
# HOST CREATION
# =====================================================================

def zabbix_node_adder(
    zapi,
    url,
    hostname,
    template_list,
    host_group_list,
    tag_list,
    macro_list
):
    """Create a Zabbix host with templates, groups, tags and macros."""

    # Prevent duplicate host creation
    existing_hosts = zapi.host.get(
        filter={"host": hostname},
        output=["hostid", "host", "name"]
    )

    if existing_hosts:
        raise RuntimeError(
            f"Host '{hostname}' already exists on {url}. "
            f"Host ID: {existing_hosts[0]['hostid']}"
        )

    # Resolve templates and host groups
    templates = get_template_ids(zapi, template_list)
    groups = get_host_group_ids(zapi, host_group_list)

    # Create host
    result = zapi.host.create({
        "host": hostname,
        "name": hostname,
        "description": JIRA_TICKET_KEY,
        "groups": groups,
        "templates": templates,
        "tags": tag_list,
        "macros": macro_list,
    })

    host_id = result["hostids"][0]

    # logger.info(
    #     f"Created host '{hostname}' with ID {host_id}",
    #     extra={
    #         "issue": JIRA_TICKET_KEY,
    #         "server": url
    #     }
    # )

    print(
        f"Created host '{hostname}' with ID {host_id}\n"
        f"Server: {url}"
    )

    return result


# =====================================================================
# HOST OPERATIONS
# =====================================================================

def zabbix_node_action(zapi, url, hostname, host, action):
    """Enable, disable or delete a Zabbix host."""

    host_id = host["hostid"]

    actions = {
        "ConnectMachine": {
            "status": 0,
            "description": "Enabled"
        },
        "DisconnectMachine": {
            "status": 1,
            "description": "Disabled"
        }
    }

    if action == "DeleteMachine":

        result = zapi.host.delete(host_id)
        description = "Deleted"

    elif action in actions:

        target_status = actions[action]["status"]
        description = actions[action]["description"]

        # Avoid unnecessary API calls if already in desired state
        if int(host["status"]) == target_status:
            message = (
                f"Host '{hostname}' is already {description.lower()}"
            )

            # logger.info(
            #     message,
            #     extra={
            #         "issue": JIRA_TICKET_KEY,
            #         "server": url
            #     }
            # )

            print(f"{message}\nServer: {url}")

            return {
                "hostids": [host_id],
                "already_in_state": True
            }

        result = zapi.host.update({
            "hostid": host_id,
            "status": target_status
        })

    else:
        raise ValueError(f"Unsupported action: {action}")

    message = f"{description} host '{hostname}'"

    # logger.info(
    #     message,
    #     extra={
    #         "issue": JIRA_TICKET_KEY,
    #         "server": url
    #     }
    # )

    print(f"{message}\nServer: {url}")

    return result


# =====================================================================
# ZABBIX ORCHESTRATOR
# =====================================================================

def zabbix_orchestrator(url, token, hostname, action):
    """Connect to Zabbix and execute the requested host operation."""

    try:
        # Connect to Zabbix API
        zapi = ZabbixAPI(url)

        zapi.session.headers.update({
            "Authorization": f"Bearer {token}"
        })

        # Create host
        if action == "CreateMachine":

            return zabbix_node_adder(
                zapi=zapi,
                url=url,
                hostname=hostname,
                template_list=ZBX_TPL_LIST,
                host_group_list=ZBX_HGRP_LIST,
                tag_list=ZBX_TAG_LIST,
                macro_list=ZBX_MACRO_LIST
            )

        # Validate action
        if action not in [
            "ConnectMachine",
            "DisconnectMachine",
            "DeleteMachine"
        ]:
            raise ValueError(f"Unsupported action: {action}")

        # Find host
        host = get_single_host(zapi, hostname, url)

        # Execute operation
        return zabbix_node_action(
            zapi=zapi,
            url=url,
            hostname=hostname,
            host=host,
            action=action
        )

    except Exception:
        # logger.exception(
        #     f"zabbix_orchestrator() failed for host '{hostname}'",
        #     extra={
        #         "issue": JIRA_TICKET_KEY,
        #         "server": url
        #     }
        # )

        # Propagate the original exception
        raise


# =====================================================================
# MAIN EXECUTION
# =====================================================================

def main():

    action = (JIRA_ABRI_ACTION or "").strip()
    hostname = (JIRA_ABRI_VMNAME or "").strip()

    if not hostname:
        raise ValueError("JIRA_ABRI_VMNAME cannot be empty.")

    if action not in [
        "CreateMachine",
        "ConnectMachine",
        "DisconnectMachine",
        "DeleteMachine"
    ]:
        raise ValueError(f"Unsupported JIRA action: {action}")

    # Normalize hostname for each Zabbix environment
    me_hostname = hostname.lower() # ME-CustomerZabbix URL
    vnk_hostname = hostname.upper() # VNK-CustomerZabbix OS

    # Handle host group exceptions
    host_group_list = list(ZBX_HGRP_LIST)

    if hostname.lower().startswith("vra-"):
        host_group_list.append("VRA")

    elif hostname.lower().startswith("vrf-"):
        host_group_list.append("VRF")

    # Create operation: URL Zabbix only
    if action == "CreateMachine":

        zabbix_orchestrator(
            url=ME_CUSTOMERZABBIX_URL,
            token=ME_CUSTOMERZABBIX_TOKEN,
            hostname=me_hostname,
            action=action
        )

        return

    # Other operations: ME and VNK Zabbix
    targets = [
        {
            "url": ME_CUSTOMERZABBIX_URL,
            "token": ME_CUSTOMERZABBIX_TOKEN,
            "hostname": me_hostname
        },
        {
            "url": VNK_CUSTOMERZABBIX_URL,
            "token": VNK_CUSTOMERZABBIX_TOKEN,
            "hostname": vnk_hostname
        }
    ]

    failures = []

    for target in targets:

        try:
            zabbix_orchestrator(
                url=target["url"],
                token=target["token"],
                hostname=target["hostname"],
                action=action
            )

        except Exception as err:

            failures.append(
                f"{target['hostname']} ({target['url']}): {err}"
            )

            # Continue to the next Zabbix server
            continue

    # Report partial or complete failure
    if failures:
        raise RuntimeError(
            "Zabbix operation failed on one or more servers:\n"
            + "\n".join(failures)
        )


# =====================================================================
# ENTRY POINT
# =====================================================================

if __name__ == "__main__":

    try:
        main()

        # logger.info(
        #     f"Zabbix operation '{JIRA_ABRI_ACTION}' completed successfully",
        #     extra={
        #         "issue": JIRA_TICKET_KEY
        #     }
        # )

    except Exception as err:

        # logger.exception(
        #     "Zabbix orchestrator failed",
        #     extra={
        #         "issue": JIRA_TICKET_KEY,
        #         "error": err
        #     }
        # )

        raise
