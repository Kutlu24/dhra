"""Common words per language for the shared-error signal (build spec 7.3 (a)).

Hand-written lists of everyday and newspaper vocabulary. They are NOT frequency
lexicons derived from a corpus; the version and source below go into every
methods statement so that a reader knows what "rare" meant.
"""

from __future__ import annotations

LEXICON_VERSION = "2"
LEXICON_SOURCE = "hand-written common-word lists (en, de, fr) shipped with DHRA; not derived from corpus frequencies"

_EN = """
a an the this that these those of in on at to for from with by as is was were are be been being it its he she they
them his her their our we you your i and or but not no so if then than there here when where who whom which what how
all any both each few more most other some such only own same just also very into over under again further once about
above below out off down up will would can could shall should may might must did do does done has have had having
said says say told tell reported report reports according account accounts event events place places year years month
months day days time times man men woman women city cities town towns village villages district districts province
provinces governor government letter letters news after before during following evening morning night week weeks
order ordered people officials official local general public between against through while because since until
"""
_DE = """
aber alle allem allen aller alles als also am an andere anderen auch auf aus bei beim bereits bis damit dann das dass
dem den denen der deren des dessen die dies diese diesem diesen dieser dieses doch dort durch ein eine einem einen einer
eines erst etwa euch fur für gegen gewesen habe haben hatte hatten hier ihm ihn ihnen ihr ihre ihrem ihren ihrer immer
indem ins ist jede jedem jeden jeder jetzt kann kein keine konnte laut mehr mit nach nachdem nicht noch nun nur oder ohne
schon sehr seine seinem seinen seiner seit sich sie sind soll sollte sondern über um und uns unter vom von vor war waren
was weil welche wenn werden wie wieder wird wir wurde wurden zum zur zwischen bericht berichtet jahr jahre monat tag tage
zeit mann frau stadt dorf bezirk provinz regierung gouverneur brief nachricht nachrichten abend morgen nacht woche
"""
_FR = """
alors apres après aucun aussi autre autres avait avant avec avoir bien cela celle celles celui cependant ces cette ceux
chaque comme contre dans depuis des deux donc dont elle elles encore entre était étaient été être fait faire ils jour jours
leur leurs lors lui mais même mois moins nous notre par parce pas pendant peu plus pour pourquoi puis quand que quel quelle
qui quoi sans selon ses son sont sous sur tandis tous tout toute toutes très une vers vous année annees années temps homme
femme ville village district province gouvernement gouverneur lettre nouvelles soir matin nuit semaine rapport
"""

COMMON_WORDS = frozenset((_EN + _DE + _FR).split())
