"""Character projections extracted from migration/recovered/story.py."""
def attitude(r):
    """Projection, not an assertion of friendship or inner state beyond Caerness."""
    if r is None:return 'unknown'
    if r['stance']<=-15 or r['trust']<=-15 or r['resentment']>=35:return 'adverse'
    if r['stance']>=20 or r['trust']>=25:return 'favorable'
    return 'neutral'

class Person:
    def __init__(self,id,name):
        self.id=id;self.name=name;self.relationships={};self.siblings=[]
        self.is_captivated_by=[];self.spouse=None;self.love_interest=None
    @property
    def friends(self):return [p for p,a in self.relationships.items() if a=='favorable']
    def dislikes(self,p):return self.relationships.get(p)=='adverse'
    def likes(self,p):return p is self or self.relationships.get(p)=='favorable'

class Town:
    def __init__(self,people,companies=()):
        self.residents=list(people);self.companies=list(companies)
    def businesses_of_type(self,business_type):
        return [v for v in self.companies if type(v).__name__==business_type]
