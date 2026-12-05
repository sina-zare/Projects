
#!/usr/bin/env python3

from pyzabbix import ZabbixAPI
import logging

# ================= CONFIGURATION =================

ZABBIX_URL = "https://vnk-zabbix.abramad.com"
ZABBIX_TOKEN = "1dd386a2d848a8345a8939968817c4ae0f1d1db4e3645b927747bbda2473692b"

HOST_GROUP = "ILO"

# Hosts to exclude (technical host names)
EXCLUDED_HOSTS = [
    "VRA-iLO026",
    "VRA-iLO007",
    "VRA-iLO008",
    "VAB-DCIMiLO001",
    "vab-nsm-ilo001",
    "VOS-PRDCMP010-iLO",
    "VOS-PRDCMP011-iLO",
    "VOS-STGCMP003-iLO",
    "VOS-STGCMP004-iLO",
    "VOS-STGCtrl001-iLo",
    "VOS-STGCtrl002-iLo",
    "VOS-STGCTRL004-iLO",
    "VOS-TSTCMP001-iLo",
    "VOS-TSTCMP002-iLo",
    "VOS-TSTCtrl001-iLo",
    "VOS-TSTCtrl002-iLo",
    "VOS-TSTCtrl003-iLo",
    "VTS-CEPHLAB-iLO001",
    "VTS-CEPHLAB-iLO002",
    "VTS-CEPHLAB-iLO003",
    "VTS-LAB-iLo001",
    "VTS-LAB-iLo002",
    "VTS-LAB-iLo003",
]


# False = Disable combined requests
COMBINE_REQUESTS = True

# Maximum number of hosts with changes
CHUNK = 20

# Safety: True only prints intended changes
DRY_RUN = False

# ==================================================


zapi = ZabbixAPI(ZABBIX_URL)
zapi.login(api_token=ZABBIX_TOKEN)

print(f"Connected to Zabbix: {ZABBIX_URL}")


groups = zapi.hostgroup.get(
    filter={"name": HOST_GROUP},
    output=["groupid", "name"],
)

if not groups:
    raise ValueError(f"Host group not found: {HOST_GROUP}")

group_ids = [group["groupid"] for group in groups]

hosts = zapi.host.get(
    groupids=group_ids,
    output=["hostid", "host"],
    selectInterfaces=["interfaceid", "type", "details"],
)

print(f"Found {len(hosts)} hosts in group '{HOST_GROUP}'\n")

updated = 0
skipped = 0
unchanged = 0
failed = 0

changed_hosts = 0
found_hosts = set()

desired_bulk = int(COMBINE_REQUESTS)


for host in hosts:

    hostname = host["host"]
    found_hosts.add(hostname)

    is_excluded = hostname in EXCLUDED_HOSTS

    # Excluded hosts must always have bulk disabled
    target_bulk = 0 if is_excluded else desired_bulk

    snmp_interfaces = [
        interface
        for interface in host["interfaces"]
        if int(interface["type"]) == 2
    ]

    if not snmp_interfaces:
        print(f"No SNMP interface: {hostname}")
        continue

    host_changed = False

    for interface in snmp_interfaces:

        interface_id = interface["interfaceid"]
        details = interface.get("details") or {}

        if "bulk" not in details:
            print(
                f"Skipping {hostname} (interface {interface_id}): "
                "bulk property missing from details"
            )
            failed += 1
            continue

        current_bulk = int(details["bulk"])

        if current_bulk == target_bulk:
            unchanged += 1
            continue

        action = "ENABLE" if target_bulk else "DISABLE"

        try:
            if DRY_RUN:
                print(
                    f"[DRY RUN] {hostname}: {action} SNMP bulk "
                    f"(interface {interface_id}): "
                    f"{current_bulk} -> {target_bulk}"
                )
            else:
                zapi.hostinterface.update(
                    interfaceid=interface_id,
                    details={"bulk": target_bulk},
                )

                print(
                    f"{hostname}: SNMP bulk "
                    f"(interface {interface_id}): "
                    f"{current_bulk} -> {target_bulk}"
                )

            updated += 1
            host_changed = True

        except Exception as err:
            print(f"Failed to update {hostname} - {interface_id}: {err}")
            failed += 1

    if host_changed:
        changed_hosts += 1

    if is_excluded:
        skipped += 1

    # Stop after processing the current host
    if changed_hosts >= CHUNK:
        print(f"Reached CHUNK limit: {CHUNK} hosts")
        break

# Excluded hosts missing from the selected group
missing_exclusions = set(EXCLUDED_HOSTS) - found_hosts

print("\n========== SUMMARY ==========")
print(f"Hosts found: {len(found_hosts)}")
print(f"Hosts changed: {changed_hosts}")
print(f"Interfaces updated/planned: {updated}")
print(f"Interfaces unchanged: {unchanged}")
print(f"Excluded hosts processed: {skipped}")
print(f"Failed interfaces: {failed}")
print(f"Excluded hosts not found in group: {missing_exclusions}")
print(f"Dry run: {DRY_RUN}")
print("==============================")
