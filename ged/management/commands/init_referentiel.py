from ged.models import CategorieDoc,Service
from django.core.management.base import BaseCommand
from django.db import transaction


def referentiel():
    services={}
    for code,name in [("DG","Direction Générale"),("AUDIT","Audit & Commissariat"),("COMPTA","Expertise Comptable"),("JURID","Conseil Juridique & Fiscal"),("INFO","Informatique & Administration")]:
        services[code],_=Service.objects.get_or_create(code_serv=code,defaults={"lib_serv":name})
    categories={}
    for prefix,name,months in [("AUD","Rapport d’audit",60),("CPT","État financier / Bilan",120),("CTR","Contrat client",60),("CRR","Courrier officiel",60),("FAC","Facture",120),("NTE","Note interne",36),("PV","Procès-verbal",60)]:
        categories[prefix],_=CategorieDoc.objects.get_or_create(lib_cat=name,defaults={"prefixe_ref":prefix,"duree_conservation_mois":months})
    return services,categories


class Command(BaseCommand):
    help = 'Initialise les services et les catégories du cabinet.'
    @transaction.atomic
    def handle(self,*args,**options):
        referentiel()
        self.stdout.write('Référentiel initialisé.')
