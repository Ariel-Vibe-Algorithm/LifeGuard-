# -*- coding: utf-8 -*-
"""
label_rules.py - title-keyword audit of the Freesound labels (decided from titles only, never from model scores).

About a fifth of the "danger" clips are not a fight or a scream by their own title: drum kicks from music packs, grenade
blasts, a boxing announcer, a book slapped on a table. The rules below are applied identically to every split and to
the fresh test set; first match wins. Removed clips (ambiguous: a bare "kick", a belt snap, a weapon) are left out of
training and of the "clean" evaluation; everything is still reported against the original labels as well.

clean(group, name) -> (y, group, reason, keep)
"""
import re

DANGER = {"scream", "blow", "blow_vocal"}


def rx(p): return re.compile(p, re.I)
FIGHT_CTX = rx(r'fight|punch|body|head|gut|face|karate|kung|flying|attack|martial|rib\b|series of kicks|fall|ass\b|leg|knee|lowkik|strong kick|breaking|tmnt|boxing|soldier')
# ---- blow group rules (first match wins) ----
B_MUSIC_KICK = rx(r'hardstyle|rawstyle|frenchcore|psycore|psytrance|flashcore|modular|volca|bassline|\bamen\b|psy kick|kick ?test|funny kick|color kick|gretsch|\b808\b|dj tools|kick_\d+_[a-g]#?\d|harha_kick|kick.*#[a-g]\b')
B_KICK = rx(r'kick')                       # bare "kick" with no fight context -> ambiguous (drum kick or fight kick)
B_WEAPON = rx(r'explosion|missile|rocket|grenade|\bknall|\bpeng\b|crossbow|arrow|\bgun')
B_ANNOUNCER = rx(r'announcer|voiceover|voice ?over|\bround ?\d|\bko\b|ko\.mp3|countdown|you lose|you win|ready to rumble|readytorumble|get_ready|intro fight|prepare2fight|pre-fight|versus|fight bell|boxing bell|impatient bell')
B_CLAP = rx(r'clap|high five|hi5|hand jive')
B_CLAP_EXCL = rx(r'slap|punch|fight|face|smack|\bhit')
B_OBJECT = rx(r'chips|flour|bag down|lettuce|celery|banana|dough|pancake|newspaper|notepad|\bbook\b|^book \d|card slap|page smack|clipboard|dishwasher|window|toilet|jojo tank|paint can|tape measure|screwdriver|hole punch|knuckles|cricket|turkey|galinha|mosquito|balloon|llama|snapping|\bflick|pop filter|plop|^pop-|crujiendo|chopping wood|heater vent|microphone|earbud|remote on|with a cup|bottle|boat ambience|campfire|flare fire|ringing|\bsax\b|fagot|recorder|piano|impulse response|\bir \(|slap house|slap reverb|karaoke|washcloth|wood crash|wooden planks|wooden noiser|horns|ice ?crash|glass smash|stirring|sucking|ear ?flapping|groan toy|wet well|garnek|pisk|pstryk|stryk|syuk|stuk|ta.ma|catching apple|ruler|foosball|patting legs|shoes\d|crash\.wav|bangcrash|schmatzen|clothes? falls?\b|glass\.wav|velcro')
B_AMBIG = rx(r'belt|meat|bag of|wood impact|bed\b|bounce|thud')
B_VOCAL = rx(r'grunt|yell|shout|scream|war ?cry|warcry|charge|soldier|henchman|vocaliz|hurt|ouch|\boof\b|hiya|hi-ya|haiyah|hyah|\barg|crowd|voice|power up|warrior|reinforcements|form ranks|hold the line|stand firm|forward!|ready for duty|fall back|faster you|come on|dying|breath|\bgah\b|men yelling|why are they fighting|witnessing a fight')
# ---- scream group ----
S_LAUGH = rx(r'laugh|giggl')
S_NONVOCAL = rx(r'\bhorns?\b|drone|firework|static|\d+hz|power ?drill|seagul|swoosh|laser|jump sound|saxophone|streetcar|phonetone|phone call|mac_sms|\bchair\b|ballon|balloon|watermel|coffee|electroshock|nikon|kidney|scary transition')
# ---- negatives ----
N_HELP = rx(r'help me|help!|au secours|saying help|youcanthelpme')
N_SCREAM = rx(r'\bscream|shriek')
N_FIGHT = rx(r'lynch mob|angry crowd|fist ?fight|street fight|punch(ing)? (in|to) the face|face slap|people fighting')



def clean(G, n):
    """One clip: original group G and Freesound title n -> (y_clean, group_clean, reason, keep)."""
    n = str(n)
    y = int(G in ("scream", "blow"))
    if G == 'blow':
        if B_MUSIC_KICK.search(n) and not rx(r'punch|fight|body|face').search(n):
            return 0, 'drums_music', 'B1_music_kick', True
        elif B_WEAPON.search(n) and not rx(r'body|punch').search(n):
            return y, 'removed', 'B2_weapon_explosion_removed', False
        elif B_ANNOUNCER.search(n):
            return 0, 'speech', 'B3_announcer_speech', True
        elif B_CLAP.search(n) and not B_CLAP_EXCL.search(n):
            return 0, 'clap', 'B4_clap', True
        elif B_OBJECT.search(n) and not rx(r'punch|fight|face|body').search(n):
            return 0, 'object', 'B5_object_nonfight', True
        elif B_KICK.search(n) and not FIGHT_CTX.search(n):
            return y, 'removed', 'B6_bare_kick_ambiguous_removed', False
        elif B_AMBIG.search(n) and not rx(r'punch|fight|face|body|slap|hit').search(n):
            return y, 'removed', 'B7_belt_meat_thud_ambiguous_removed', False
        elif B_VOCAL.search(n):
            return y, 'blow_vocal', 'B8_vocal_regroup(y kept 1)', True
    elif G == 'scream':
        if S_LAUGH.search(n):
            return 0, 'laughter', 'S1_laugh_in_scream', True
        elif S_NONVOCAL.search(n) and (not rx(r'scream').search(n) or rx(r'ballon|balloon').search(n)):
            return 0, 'object', 'S2_nonvocal_in_scream', True
    else:
        if N_HELP.search(n):
            return 1, 'scream', 'N1_help_call', True
        elif N_SCREAM.search(n) and not S_LAUGH.search(n):
            return 1, 'scream', 'N2_scream_title_in_negative', True
        elif N_FIGHT.search(n):
            return 1, 'blow_vocal', 'N3_fight_title_in_negative', True
    return y, G, '', True
