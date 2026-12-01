from .init_referentiel import referentiel
from datetime import date
from io import BytesIO
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from reportlab.pdfgen.canvas import Canvas
from ged.models import CategorieDoc,Document,Dossier,JournalAudit,Service,Utilisateur
from ged.services import add_version

class Command(BaseCommand):
    help="Crée un jeu de démonstration local réutilisable."
    @transaction.atomic
    def handle(self,*args,**options):
        if not settings.DEBUG:
            raise CommandError("Les comptes de démonstration sont réservés au développement.")
        services,categories=referentiel()
        users={}
        for username,role,service,password in [("admin","ADMIN","DG","Admin@2026"),("archiviste","ARCHIVISTE","INFO","Arch@2026"),("consultant1","AGENT","AUDIT","Consult@2026"),("comptable1","AGENT","COMPTA","Compta@2026")]:
            user,new=Utilisateur.objects.get_or_create(username=username,defaults={"matricule":"DEMO-"+username,"role":role,"service":services[service]})
            if new:
                user.set_password(password)
                user.save()
            users[username]=user
        samples=[("DG","Gouvernance","PV","Procès-verbal de la revue annuelle","CONFIDENTIEL","admin","ACTIF"),
            ("AUDIT","Missions d’audit","AUD","Rapport de mission — exercice 2025","RESTREINT","consultant1","DEFINITIF"),
            ("COMPTA","Comptes annuels","CPT","Bilan de clôture — dossier Horizon","RESTREINT","comptable1","INTERMEDIAIRE"),
            ("JURID","Conventions","CTR","Convention de mission de conseil","RESTREINT","archiviste","ACTIF"),
            ("INFO","Procédures internes","NTE","Procédure de classement documentaire","PUBLIC_INTERNE","archiviste","ACTIF")]
        for code,folder,prefix,title,level,owner,state in samples:
            root,_=Dossier.objects.get_or_create(service=services[code],nom_doss=folder,dossier_parent=None,defaults={"cree_par":users["admin"]})
            child,_=Dossier.objects.get_or_create(service=services[code],nom_doss="2026",dossier_parent=root,defaults={"cree_par":users["admin"]})
            if Document.objects.filter(dossier=child,titre_doc=title).exists():
                continue
            doc=Document.objects.create(titre_doc=title,niveau_confidentialite=level,date_document=date(2026,1,31),dossier=child,categorie=categories[prefix],proprietaire=users[owner],mots_cles="démonstration, cabinet")
            buffer=BytesIO()
            pdf=Canvas(buffer)
            pdf.setTitle(title)
            pdf.drawImage(str(settings.BASE_DIR/"ged/static/ged/golden-consulting.jpg"),50,725,width=60,height=60)
            pdf.setFillColorRGB(.06,.17,.35)
            pdf.setFont("Helvetica-Bold",18)
            pdf.drawString(50,680,title)
            pdf.setFont("Helvetica",12)
            for y,line in enumerate([doc.ref_doc,services[code].lib_serv,"Document fictif de démonstration.", "Golden Consulting SARL | Abidjan"]):
                pdf.drawString(50,642-y*24,line)
            pdf.save()
            add_version(doc,users[owner],ContentFile(buffer.getvalue(),name=prefix+"-demo.pdf"),"v1.0")
            JournalAudit.objects.create(utilisateur=users[owner],document=doc,action="CREATION",details_action="Import de démonstration")
            if state!="ACTIF":
                Document.objects.filter(pk=doc.pk).update(statut_cycle_vie=state)
                JournalAudit.objects.create(utilisateur=users["archiviste"],document=doc,action="SCELLAGE_DEFINITIF" if state=="DEFINITIF" else "ARCHIVAGE_INTER",details_action="Classement initial de démonstration")
        self.stdout.write(self.style.SUCCESS("Démonstration prête."))
