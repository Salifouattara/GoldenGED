import calendar
import hashlib
import uuid
from datetime import date
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

ROLES = (("ADMIN","Administrateur système"),("ARCHIVISTE","Archiviste"),("AGENT","Collaborateur"))
LEVELS = (("PUBLIC_INTERNE","Public interne"),("RESTREINT","Restreint au service"),("CONFIDENTIEL","Confidentiel"))
STATES = (("ACTIF","Actif"),("INTERMEDIAIRE","Archive intermédiaire"),("DEFINITIF","Archive définitive"))
TYPES = (("INTERNE_USER","Collaborateur"),("INTERNE_SERVICE","Service"),("LIEN_EXTERNE","Lien externe"))
RIGHTS = (("LECTURE","Lecture"),("TELECHARGEMENT","Lecture et téléchargement"),("MODIFICATION","Ajout de version"))
ACTIONS = [(v,v.replace("_"," ").capitalize()) for v in "CONNEXION CREATION CONSULTATION TELECHARGEMENT NOUVELLE_VERSION MODIFICATION_META PARTAGE ACCES_EXTERNE ARCHIVAGE_INTER SCELLAGE_DEFINITIF VERIF_INTEGRITE".split()]

class Service(models.Model):
    code_serv = models.CharField(max_length=15, unique=True)
    lib_serv = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    def __str__(self):
        return self.lib_serv

class Utilisateur(AbstractUser):
    matricule = models.CharField(max_length=20, unique=True)
    role = models.CharField(max_length=12, choices=ROLES, default="AGENT")
    telephone = models.CharField(max_length=25, blank=True)
    service = models.ForeignKey(Service,on_delete=models.PROTECT,related_name="utilisateurs",null=True,blank=True)
    REQUIRED_FIELDS = ["matricule"]

class Dossier(models.Model):
    nom_doss = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)
    dossier_parent = models.ForeignKey("self",on_delete=models.CASCADE,null=True,blank=True,related_name="sous_dossiers")
    service = models.ForeignKey(Service,on_delete=models.CASCADE,related_name="dossiers")
    cree_par = models.ForeignKey(Utilisateur,on_delete=models.SET_NULL,null=True)
    def __str__(self):
        return f"{self.service.code_serv} / {self.nom_doss}"

class CategorieDoc(models.Model):
    lib_cat = models.CharField(max_length=100,unique=True)
    prefixe_ref = models.CharField(max_length=10,default="DOC")
    duree_conservation_mois = models.PositiveIntegerField(default=60)
    def __str__(self):
        return self.lib_cat

class Document(models.Model):
    ref_doc = models.CharField(max_length=30,unique=True,editable=False)
    titre_doc = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    mots_cles = models.CharField(max_length=255,blank=True,help_text="Séparés par des virgules")
    date_document = models.DateField()
    niveau_confidentialite = models.CharField(max_length=20,choices=LEVELS)
    statut_cycle_vie = models.CharField(max_length=15,choices=STATES,default="ACTIF")
    date_fin_conservation = models.DateField(null=True,blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)
    date_modification = models.DateTimeField(auto_now=True)
    dossier = models.ForeignKey(Dossier,on_delete=models.PROTECT,related_name="documents")
    categorie = models.ForeignKey(CategorieDoc,on_delete=models.PROTECT,related_name="documents")
    proprietaire = models.ForeignKey(Utilisateur,on_delete=models.PROTECT,related_name="documents_crees")
    @transaction.atomic
    def save(self,*args,**kwargs):
        new = self._state.adding
        if new:
            self.ref_doc = uuid.uuid4().hex[:30]
        elif Document.objects.select_for_update().get(pk=self.pk).statut_cycle_vie != "ACTIF":
            raise ValidationError("Archive verrouillée.")
        year, month = divmod(self.date_document.year*12+self.date_document.month-1+self.categorie.duree_conservation_mois,12)
        self.date_fin_conservation = date(year,month+1,min(self.date_document.day,calendar.monthrange(year,month+1)[1]))
        super().save(*args,**kwargs)
        if new:
            self.ref_doc = f"{self.categorie.prefixe_ref}-{timezone.localdate().year}-{self.pk:04d}"
            Document.objects.filter(pk=self.pk).update(ref_doc=self.ref_doc)
    def delete(self,*args,**kwargs):
        if self.statut_cycle_vie != "ACTIF":
            raise ValidationError("Archive verrouillée.")
        return super().delete(*args,**kwargs)

def digest(file):
    file.seek(0)
    sha = hashlib.sha256()
    for chunk in file.chunks():
        sha.update(chunk)
    file.seek(0)
    return sha.hexdigest()

class VersionDocument(models.Model):
    document = models.ForeignKey(Document,on_delete=models.CASCADE,related_name="versions")
    num_version = models.CharField(max_length=15)
    fichier = models.FileField(upload_to="ged_archives/%Y/%m/")
    nom_fichier_origine = models.CharField(max_length=255)
    taille_octets = models.BigIntegerField()
    type_mime = models.CharField(max_length=100)
    empreinte_sha256 = models.CharField(max_length=64,editable=False)
    commentaire_version = models.CharField(max_length=255,blank=True)
    date_upload = models.DateTimeField(auto_now_add=True)
    auteur = models.ForeignKey(Utilisateur,on_delete=models.PROTECT)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["document","num_version"],name="unique_revision")]
        ordering = ["-pk"]
    @transaction.atomic
    def save(self,*args,**kwargs):
        if self.pk or Document.objects.select_for_update().get(pk=self.document_id).statut_cycle_vie != "ACTIF":
            raise ValidationError("Version verrouillée.")
        self.empreinte_sha256 = digest(self.fichier)
        self.taille_octets = self.fichier.size
        super().save(*args,**kwargs)

class Partage(models.Model):
    document = models.ForeignKey(Document,on_delete=models.CASCADE,related_name="partages")
    type_partage = models.CharField(max_length=20,choices=TYPES)
    droit_acces = models.CharField(max_length=20,choices=RIGHTS)
    emetteur = models.ForeignKey(Utilisateur,on_delete=models.CASCADE,related_name="partages_emis")
    destinataire_user = models.ForeignKey(Utilisateur,on_delete=models.CASCADE,null=True,blank=True,related_name="partages_recus")
    destinataire_service = models.ForeignKey(Service,on_delete=models.CASCADE,null=True,blank=True)
    token_lien = models.UUIDField(default=uuid.uuid4,unique=True)
    mot_de_passe_lien = models.CharField(max_length=128,blank=True,null=True)
    date_expiration = models.DateTimeField(null=True,blank=True)
    est_actif = models.BooleanField(default=True)
    date_partage = models.DateTimeField(auto_now_add=True)

class JournalAudit(models.Model):
    utilisateur = models.ForeignKey(Utilisateur,on_delete=models.SET_NULL,null=True,blank=True)
    document = models.ForeignKey(Document,on_delete=models.SET_NULL,null=True,blank=True)
    action = models.CharField(max_length=24,choices=ACTIONS)
    details_action = models.TextField()
    adresse_ip = models.GenericIPAddressField(null=True,blank=True)
    date_heure = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["-pk"]
    def save(self,*args,**kwargs):
        if self.pk:
            raise ValidationError("Journal en lecture seule.")
        super().save(*args,**kwargs)
    def delete(self,*args,**kwargs):
        raise ValidationError("Journal en lecture seule.")
