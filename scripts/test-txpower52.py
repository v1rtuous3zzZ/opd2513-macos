#!/usr/bin/env python3
"""Execute the patched STA helpers. Optional argument is the pristine mac.c."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

patch = Path(__file__).with_name("ath12k-power.patch").read_text()
name = "ath12k-sta-power.patch"
assert f'("{name}", ["mac.c", "core.h"])' in patch
lines = patch.split("+++ b/tools/patches/" + name + "\n")[1].splitlines()[1:]
inner = "".join(line[1:] + "\n" for line in lines)
assert "ath12k_mac_apply_link_power(ar, arvif, bss_conf->txpower, true);" in inner
assert "ath12k_mac_apply_link_power(ar, arvif, info->txpower, false);" in inner
assert "link_conf && !ath12k_mac_link_power_target" in inner

stub = r"""
#include <stddef.h>
#include <stdbool.h>
#include <limits.h>
#include <assert.h>
enum { NL80211_TX_POWER_AUTOMATIC, WMI_VDEV_TYPE_STA, ATH12K_HW_WCN7860_HW20,
       WMI_VDEV_PARAM_TX_PWRLIMIT, NL80211_BAND_2GHZ, NL80211_BAND_5GHZ,
       NL80211_BAND_6GHZ };
struct base { int hw_rev; };
struct ath12k { struct base *ab; bool opd_sta_fallback; };
struct vif { int vdev_type; void *vif; };
struct ath12k_link_vif { struct vif *ahvif; int link_id, vdev_id, txpower; };
struct channel { int band, max_reg_power, max_power; };
struct cfg80211_chan_def { struct channel *chan; };
static struct channel ch = { NL80211_BAND_2GHZ, 19, 22 };
static int missing, fail, sent, radio, dbm, id;
#define ath12k_warn(...) ((void)0)
#define min(a,b) ((a)<(b)?(a):(b))
static int ath12k_mac_vif_link_chan(void *v, int link, struct cfg80211_chan_def *d)
{
    assert(v == &ch && link == 2);
    d->chan = &ch;
    return missing;
}
static int ath12k_wmi_vdev_set_param_cmd(struct ath12k *ar, int dev, int cmd, int val)
{
    assert(ar && cmd == WMI_VDEV_PARAM_TX_PWRLIMIT);
    sent++; id = dev; dbm = val;
    return fail;
}
static int pdev_fail;
static int ath12k_mac_txpower_recalc(struct ath12k *ar) { assert(ar); radio++; return pdev_fail; }
"""
cases = r"""
int main(void)
{
    struct base ab = { ATH12K_HW_WCN7860_HW20 };
    struct ath12k ar = { &ab, false };
    struct vif vif = { WMI_VDEV_TYPE_STA, &ch };
    struct ath12k_link_vif link = { &vif, 2, 9, 13 };
    #define apply(v,a) ath12k_mac_apply_link_power(&ar, &link, v, a)
    apply(12, true);
    assert(sent == 1 && id == 9 && dbm == 12 && !radio && !link.txpower);
    link.vdev_id = 10;
    apply(12, true);
    assert(sent == 2 && id == 10 && dbm == 12);
    ch.band = NL80211_BAND_5GHZ;
    apply(31, false);
    assert(dbm == 19);
    ch.max_power = 17;
    apply(INT_MAX, false);
    apply(0, false);
    apply(-1, false);
    assert(sent == 6 && dbm == 17 && !radio);
    fail = -5;
    apply(25, true);
    assert(radio == 1 && link.txpower == 17);
    apply(8, false);
    assert(radio == 2 && link.txpower == 8);
    fail = 0;
    assert(ar.opd_sta_fallback);
    link.txpower = 0;
    pdev_fail = -5;
    apply(17, true);
    assert(link.txpower == 17 && ar.opd_sta_fallback && radio == 3);
    pdev_fail = 0;
    apply(17, true);
    assert(sent == 10 && !link.txpower && radio == 4 && !ar.opd_sta_fallback);
    missing = 1;
    apply(7, false);
    assert(link.txpower == 7 && radio == 5);
    missing = 0;
    ch.max_reg_power = 0;
    apply(INT_MAX, true);
    apply(25, false);
    assert(link.txpower == 7 && sent == 10);
    ch.max_reg_power = 20;
    ch.band = NL80211_BAND_6GHZ;
    apply(12, true);
    apply(11, false);
    assert(link.txpower == 11 && radio == 6);
    ch.band = NL80211_BAND_2GHZ;
    vif.vdev_type = 0;
    apply(15, false);
    vif.vdev_type = WMI_VDEV_TYPE_STA;
    ab.hw_rev = 0;
    apply(14, false);
    assert(sent == 10 && radio == 8 && link.txpower == 14);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    if len(sys.argv) == 3 and sys.argv[1] == '--prepared':
        prepared = Path(sys.argv[2]).read_text()
        code = prepared.split("static void ath12k_bss_assoc(")[0]
    elif len(sys.argv) > 1:
        source = root / "mac.c"
        source.write_text(Path(sys.argv[1]).read_text())
        subprocess.run(["patch", "-p1", "-F0"], input=inner.split("--- a/core.h")[0], text=True, cwd=root, check=True)
        code = source.read_text().split("static void ath12k_bss_assoc(")[0]
    else:
        code = "\n".join(line[1:] for line in inner.split("@@ -3952,")[0].splitlines()
                         if line.startswith("+"))
    code = code[code.index("static bool ath12k_mac_link_power_target("):]
    exe = root / "test"
    subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-Wall", "-Werror",
                    "-x", "c", "-", "-o", exe], input=stub + code + cases, text=True, check=True)
    subprocess.run([exe], check=True)
    if '--prepared' in sys.argv:
        # Exercise the production reducer too; the PDEV register writes are the only mock here.
        reduce = prepared.split('static int ath12k_mac_txpower_recalc(struct ath12k *ar)\n{',1)[1].split('\n}',1)[0]
        reduce = 'static int ath12k_mac_txpower_recalc(struct ath12k *ar)\n{' + reduce + '\n}\n'
        real = stub.split('static int pdev_fail;')[0].replace(
            'struct ath12k {', 'struct ath12k { struct ath12k_pdev *pdev; unsigned min_tx_power, max_tx_power, txpower_limit_2g, txpower_limit_5g;')
        real += r"""
typedef unsigned u32;
struct ath12k_pdev {struct {int supported_bands;} cap; int pdev_id;};
static struct ath12k_link_vif links[2];
#define list_for_each_entry(it,head,node) for(it=links; it!=links+2; ++it)
#define lockdep_assert_wiphy(...) ((void)0)
#define ath12k_dbg(...) ((void)0)
#define min_t(t,a,b) ((t)(a)<(t)(b)?(t)(a):(t)(b))
#define max_t(t,a,b) ((t)(a)>(t)(b)?(t)(a):(t)(b))
enum {WMI_HOST_WLAN_2GHZ_CAP=1,WMI_HOST_WLAN_5GHZ_CAP=2,
      WMI_PDEV_PARAM_TXPOWER_LIMIT2G=3,WMI_PDEV_PARAM_TXPOWER_LIMIT5G=4};
static int requested[5], reject;
static int ath12k_wmi_pdev_set_param(struct ath12k *ar, int cmd, int val, int id) {
    assert(ar && id==4 && (cmd==3 || cmd==4));
    if(cmd==reject) return -5;
    requested[cmd]=val;radio++;return 0;
}
""" + reduce + code + r"""
int main(void) {
    struct base ab={ATH12K_HW_WCN7860_HW20};
    struct ath12k_pdev pd={{3},4};
    struct ath12k ar={.ab=&ab,.pdev=&pd,.max_tx_power=30};
    struct vif vif={WMI_VDEV_TYPE_STA,&ch};
    links[0].ahvif=&vif;links[0].link_id=2;links[0].vdev_id=9;
    #define assoc(v) ath12k_mac_apply_link_power(&ar,links,v,true)
    fail=-1;assoc(8);
    assert(requested[3]==16 && requested[4]==16 && ar.opd_sta_fallback);
    links[0].vdev_id++;links[0].txpower=0;
    fail=0;reject=4;assoc(17);
    assert(requested[3]==34 && requested[4]==16 && ar.opd_sta_fallback && links[0].txpower==17);
    reject=0;assoc(17);
    assert(requested[4]==34 && !ar.opd_sta_fallback && !links[0].txpower);
    links[1].txpower=10;fail=-1;assoc(8);
    fail=0;assoc(18);
    assert(requested[3]==20 && requested[4]==20 && dbm==18 && !links[0].txpower);
    assert(radio==8);
}
"""
        subprocess.run([os.environ.get("CC","cc"), "-std=gnu11","-Wall","-Werror","-x","c","-","-o",exe],
                       input=real,text=True,check=True)
        subprocess.run([exe],check=True)
        print('PASS: real PDEV reducer, partial firmware failure, second vif and reconnect')
print("STA link power tests passed")
