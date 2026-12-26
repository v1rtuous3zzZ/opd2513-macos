#!/usr/bin/env python3
"""Replay the actual netdev dispatch with consuming callbacks, including singleton RX."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ath = Path(sys.argv[1])
s = (ath/'src/nw_netdev.c').read_text()
def span(a,b):
    i=s.index(a)
    return s[i:s.index(b,i)]
code = r"""
#include <assert.h>
#include <errno.h>
#include <stddef.h>
struct list_head { struct list_head *next; };
struct sk_buff;
struct net_device {
  int (*input)(struct net_device *,struct sk_buff *);
  void (*input_flush)(struct net_device *);
  struct {unsigned rx_dropped;} stats;
  int held,flushes,delivered;
};
struct sk_buff { struct list_head list; struct net_device *dev; int consumed; };
static void kfree_skb(struct sk_buff *p){assert(!p->consumed);p->consumed=1;p->dev=NULL;}
static struct list_head head;
#define list_empty(l) ((l)->next==(l))
#define list_first_entry(l,t,m) ((t*)(l)->next)
static void skb_list_del_init(struct sk_buff *p){head.next=p->list.next;}
static int input(struct net_device *d,struct sk_buff *p){d->held++;kfree_skb(p);return 0;}
static void flush(struct net_device *d){d->delivered+=d->held;d->held=0;d->flushes++;}
""" + span('static int opd_receive_one(', 'struct sk_buff *skb_gso_segment(') + span(
    'void netif_receive_skb_list(', 'void netif_stop_subqueue(') + r"""
int main(void){
  struct net_device a={.input=input,.input_flush=flush}, b=a, no={0};
  struct sk_buff arp={.dev=&a}, dhcp={.dev=&a}, dropped={.dev=&no};
  assert(!netif_receive_skb(&arp) && arp.consumed && a.delivered==1 && !a.held);
  assert(!netif_rx(&dhcp) && dhcp.consumed && a.delivered==2 && a.flushes==2);
  assert(netif_rx(&dropped)==-ENODEV && no.stats.rx_dropped==1 && dropped.consumed);
  struct sk_buff p[68]={0};
  head.next=&head;
  netif_receive_skb_list(&head);
  for(int i=67;i>=0;i--){
    p[i].dev=i<2 || i>=66 ? &a : &b;
    p[i].list.next=head.next;head.next=&p[i].list;
  }
  netif_receive_skb_list(&head);
  assert(a.flushes==4 && a.delivered==6 && b.flushes==1 && b.delivered==64);
  for(int i=0;i<68;i++)assert(p[i].consumed);
  assert(!a.held && !b.held);
}
"""
with tempfile.TemporaryDirectory() as temp:
    out=Path(temp)/'rx'
    subprocess.run([os.getenv('CC','cc'),'-std=gnu11','-Wall','-Werror','-x','c','-','-o',out],
                   input=code,text=True,check=True)
    subprocess.run([out],check=True)
print('PASS: single packet delivery, consumed skb, empty list, mixed devices and batch flush')
