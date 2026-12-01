import uuid
from pathlib import Path
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.utils import timezone
from PIL import Image, UnidentifiedImageError
from .models import Document, JournalAudit, Partage, VersionDocument, digest

def admin(user):
    return user.is_superuser or user.role == "ADMIN"

def archivist(user):
    return admin(user) or user.role == "ARCHIVISTE"

def live_shares():
    return Partage.objects.filter(est_actif=True).filter(Q(date_expiration__isnull=True)|Q(date_expiration__gt=timezone.now()))

def received(user):
    target = Q(type_partage="INTERNE_USER",destinataire_user=user)
    if user.service_id:
        target |= Q(type_partage="INTERNE_SERVICE",destinataire_service_id=user.service_id)
    return live_shares().filter(target)

def visible(user):
    docs = Document.objects.select_related("dossier__service","categorie","proprietaire")
    if admin(user):
        return docs
    scope = Q(niveau_confidentialite="PUBLIC_INTERNE") | Q(pk__in=received(user).values("document"))
    scope |= Q(niveau_confidentialite="CONFIDENTIEL",proprietaire=user)
    restricted = Q(niveau_confidentialite="RESTREINT")
    return docs.filter(scope | (restricted if archivist(user) else restricted & Q(dossier__service_id=user.service_id)))

def controls(user,doc):
    return archivist(user) or doc.proprietaire_id == user.pk

def rights(user,doc):
    if controls(user,doc):
        return True,True
    grants = set(received(user).filter(document=doc).values_list("droit_acces",flat=True))
    ordinary = doc.niveau_confidentialite=="PUBLIC_INTERNE" or (doc.niveau_confidentialite=="RESTREINT" and doc.dossier.service_id==user.service_id)
    return ordinary or bool(grants & {"TELECHARGEMENT","MODIFICATION"}), "MODIFICATION" in grants

def require(ok):
    if not ok:
        raise PermissionDenied

def audit(request,action,doc=None,details=""):
    JournalAudit.objects.create(utilisateur=request.user if request.user.is_authenticated else None,document=doc,
        adresse_ip=request.META.get("REMOTE_ADDR"),action=action,details_action=details or (doc.ref_doc if doc else action))

def upload_type(file):
    if not file or not 0 < file.size <= 25*1024*1024:
        raise ValidationError("Choisissez un fichier de 1 octet à 25 Mo.")
    head = file.read(8)
    file.seek(0)
    if head.startswith(b"%PDF-"):
        return "application/pdf",".pdf"
    try:
        with Image.open(file) as img:
            kind = img.format
            img.verify()
        return {"PNG":("image/png",".png"),"JPEG":("image/jpeg",".jpg"),"WEBP":("image/webp",".webp")}[kind]
    except (UnidentifiedImageError, OSError, KeyError, Image.DecompressionBombError, SyntaxError, ValueError):
        raise ValidationError("Formats acceptés : PDF, PNG, JPEG et WebP.")
    finally:
        file.seek(0)

def add_version(doc,user,file,label,comment=""):
    mime,suffix = upload_type(file)
    original = Path(file.name).name
    file.name = uuid.uuid4().hex+suffix
    return VersionDocument.objects.create(document=doc,auteur=user,fichier=file,num_version=label,
        commentaire_version=comment,nom_fichier_origine=original,type_mime=mime)

def intact(version):
    try:
        with version.fichier.open("rb") as file:
            return digest(file)==version.empreinte_sha256
    except OSError:
        return False
