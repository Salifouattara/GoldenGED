import csv
from collections import Counter
from datetime import date
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password,make_password
from django.contrib.auth.views import LoginView
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q,Sum
from django.http import FileResponse,Http404,HttpResponse
from django.shortcuts import get_object_or_404,redirect,render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from .forms import DocumentForm,FolderForm,RevisionForm,ShareForm,UploadForm,UserForm
from .models import CategorieDoc,Document,Dossier,JournalAudit,LEVELS,Partage,Service,STATES,Utilisateur,VersionDocument
from .services import add_version,admin,archivist,audit,controls,intact,live_shares,require,rights,visible

class Login(LoginView):
    template_name = "ged/login.html"
    redirect_authenticated_user = True
    def form_valid(self,form):
        response = super().form_valid(form)
        audit(self.request,"CONNEXION")
        return response

@login_required
def dashboard(r):
    docs = visible(r.user)
    states = Counter(docs.values_list("statut_cycle_vie",flat=True))
    charts = [dict(Counter(docs.values_list(key,flat=True))) for key in ("dossier__service__lib_serv","categorie__lib_cat")]
    return render(r,"ged/dashboard.html",{"total":sum(states.values()),"active":states["ACTIF"],"sealed":states["DEFINITIF"],
        "size":VersionDocument.objects.filter(document__in=docs).aggregate(v=Sum("taille_octets"))["v"] or 0,
        "shares":live_shares().filter(document__in=docs).count(),"charts":charts,"docs":docs.order_by("-date_modification")[:6]})

def folder_tree(user,docs):
    folders = Dossier.objects.select_related("service").order_by("nom_doss")
    counts = Counter(docs.values_list("dossier_id",flat=True))
    nodes = {f.pk:{"folder":f,"children":[],"count":counts[f.pk]} for f in folders}
    groups = {}
    for n in nodes.values():
        f=n["folder"]
        if f.dossier_parent_id:
            nodes[f.dossier_parent_id]["children"].append(n)
        else:
            groups.setdefault(f.service,[]).append(n)
    def summarize(items):
        result=[]
        for n in items:
            n["children"]=summarize(n["children"])
            n["count"]+=sum(c["count"] for c in n["children"])
            if n["count"] or archivist(user) or n["folder"].service_id==user.service_id:
                result.append(n)
        return result
    return [(s,roots) for s,items in groups.items() if (roots:=summarize(items))]

@login_required
def explorer(r):
    docs = visible(r.user)
    tree = folder_tree(r.user,docs)
    q = r.GET.get("q","").strip()
    if q:
        docs=docs.filter(Q(titre_doc__icontains=q)|Q(ref_doc__icontains=q)|Q(mots_cles__icontains=q))
    for field,key in [("service","dossier__service_id"),("categorie","categorie_id"),("dossier","dossier_id"),("statut","statut_cycle_vie"),("niveau","niveau_confidentialite"),("date_debut","date_document__gte"),("date_fin","date_document__lte")]:
        val=r.GET.get(field)
        if not val:
            continue
        if key.endswith("_id") and not val.isdecimal():
            raise Http404
        if field.startswith("date_"):
            try:
                val=date.fromisoformat(val)
            except ValueError:
                raise Http404
        if field=="dossier":
            descendants=[int(val)]
            frontier=descendants[:]
            while frontier:
                frontier=list(Dossier.objects.filter(dossier_parent_id__in=frontier).exclude(pk__in=descendants).values_list("pk",flat=True))
                descendants.extend(frontier)
            docs=docs.filter(dossier_id__in=descendants)
        else:
            docs=docs.filter(**{key:val})
    page=Paginator(docs.order_by("-date_modification"),25).get_page(r.GET.get("page"))
    params=r.GET.copy()
    params.pop("page",None)
    return render(r,"ged/explorateur.html",{"tree":tree,"docs":page,"params":params.urlencode(),"services":Service.objects.all(),
        "categories":CategorieDoc.objects.all(),"states":STATES,"levels":LEVELS})

@login_required
def edit(r,pk=None):
    doc=get_object_or_404(visible(r.user),pk=pk) if pk else None
    if doc:
        require(controls(r.user,doc) and doc.statut_cycle_vie=="ACTIF")
    form=(DocumentForm if doc else UploadForm)(r.POST or None,r.FILES or None,instance=doc,user=r.user,initial={"date_document":timezone.localdate()})
    if r.method=="POST" and form.is_valid():
        try:
            with transaction.atomic():
                obj=form.save(commit=False)
                if not doc:
                    obj.proprietaire=r.user
                obj.save()
                if not doc:
                    add_version(obj,r.user,form.cleaned_data["fichier"],"v1.0")
                audit(r,"MODIFICATION_META" if doc else "CREATION",obj)
            return redirect("detail",obj.pk)
        except ValidationError as exc:
            form.add_error(None,exc)
    return render(r,"ged/document_upload.html",{"form":form,"title":"Modifier les métadonnées" if doc else "Importer un document"})

@login_required
def detail(r,pk):
    doc=get_object_or_404(visible(r.user),pk=pk)
    download,revise=rights(r.user,doc)
    return render(r,"ged/document_detail.html",{"doc":doc,"version":doc.versions.first(),"download":download,
        "revise":revise,"controls":controls(r.user,doc),"archivist":archivist(r.user),"revision":RevisionForm(),
        "sharing":ShareForm(),"history":JournalAudit.objects.filter(document=doc)[:30]})

@login_required
@require_POST
@transaction.atomic
def action(r,pk,op):
    doc=get_object_or_404(visible(r.user).select_for_update(of=("self",)),pk=pk)
    manager=controls(r.user,doc)
    if op=="integrite":
        versions=list(doc.versions.all())
        ok=bool(versions) and all(intact(v) for v in versions)
        note="Intégrité certifiée conforme" if ok else "Alerte altération détectée"
        audit(r,"VERIF_INTEGRITE",doc,note)
        (messages.success if ok else messages.error)(r,note)
    elif op=="version":
        require(doc.statut_cycle_vie=="ACTIF" and rights(r.user,doc)[1])
        form=RevisionForm(r.POST,r.FILES)
        if form.is_valid():
            v=form.cleaned_data
            if doc.versions.filter(num_version=v["num_version"]).exists():
                messages.error(r,"Ce numéro de version existe déjà.")
            else:
                try:
                    add_version(doc,r.user,v["fichier"],v["num_version"],v["commentaire_version"])
                    audit(r,"NOUVELLE_VERSION",doc,v["num_version"])
                    messages.success(r,"Version enregistrée.")
                except ValidationError as exc:
                    messages.error(r," ".join(exc.messages))
        else:
            messages.error(r,form.errors.as_text())
    elif op in ("intermediaire","definitif"):
        require(archivist(r.user) and doc.statut_cycle_vie!="DEFINITIF")
        if op=="intermediaire":
            require(doc.statut_cycle_vie=="ACTIF")
        elif not doc.versions.exists() or not all(intact(v) for v in doc.versions.all()):
            audit(r,"VERIF_INTEGRITE",doc,"Échec du contrôle avant scellage")
            messages.error(r,"Scellage bloqué. Vérifiez les fichiers.")
            return redirect("detail",pk)
        Document.objects.filter(pk=pk).update(statut_cycle_vie=op.upper(),date_modification=timezone.now())
        audit(r,"ARCHIVAGE_INTER" if op=="intermediaire" else "SCELLAGE_DEFINITIF",doc)
    elif op=="partage":
        require(manager)
        form=ShareForm(r.POST)
        if form.is_valid():
            share=form.save(commit=False)
            share.document,share.emetteur=doc,r.user
            if share.type_partage=="LIEN_EXTERNE" and form.cleaned_data["password"]:
                share.mot_de_passe_lien=make_password(form.cleaned_data["password"])
            share.save()
            audit(r,"PARTAGE",doc,share.get_type_partage_display())
            messages.success(r,"Partage créé.")
        else:
            messages.error(r,form.errors.as_text())
    elif op=="revoquer":
        require(manager)
        share=get_object_or_404(doc.partages,pk=r.POST.get("partage"))
        share.est_actif=False
        share.save(update_fields=["est_actif"])
        audit(r,"PARTAGE",doc,"Révocation du partage")
    else:
        raise Http404
    return redirect("detail",pk)

def stream(version,download):
    if not version:
        raise Http404
    try:
        handle=version.fichier.open("rb")
    except FileNotFoundError:
        raise Http404
    response=FileResponse(handle,as_attachment=download,filename=version.nom_fichier_origine,content_type=version.type_mime)
    response["X-Frame-Options"]="SAMEORIGIN"
    response["Cache-Control"]="private, no-store"
    response["Content-Security-Policy"]="sandbox; frame-ancestors 'self'"
    return response

@login_required
def file_view(r,pk,vid):
    doc=get_object_or_404(visible(r.user),pk=pk)
    version=get_object_or_404(doc.versions,pk=vid)
    download=r.GET.get("telecharger")=="1"
    require(not download or rights(r.user,doc)[0])
    result=stream(version,download)
    audit(r,"TELECHARGEMENT" if download else "CONSULTATION",doc,version.num_version)
    return result

@never_cache
def external(r,token):
    share=get_object_or_404(live_shares(),token_lien=token,type_partage="LIEN_EXTERNE",date_expiration__isnull=False)
    key="share_"+str(token)
    granted=not share.mot_de_passe_lien or r.session.get(key)
    if not granted and r.method=="POST":
        granted=check_password(r.POST.get("password",""),share.mot_de_passe_lien)
        if granted:
            r.session.cycle_key()
            r.session[key]=True
        else:
            messages.error(r,"Mot de passe incorrect.")
    if "fichier" in r.GET:
        require(granted)
        download=r.GET["fichier"]=="telecharger"
        require(not download or share.droit_acces=="TELECHARGEMENT")
        result=stream(share.document.versions.first(),download)
        audit(r,"ACCES_EXTERNE",share.document,"Téléchargement" if download else "Lecture")
        return result
    if granted:
        audit(r,"ACCES_EXTERNE",share.document,"Ouverture du partage")
    return render(r,"ged/partage_externe.html",{"share":share,"granted":granted})

@login_required
def manage(r,kind):
    users=kind=="utilisateurs"
    require(admin(r.user) if users else archivist(r.user))
    form=(UserForm if users else FolderForm)(r.POST or None)
    if r.method=="POST" and form.is_valid():
        obj=form.save(commit=False)
        if not users:
            obj.cree_par=r.user
        obj.save()
        messages.success(r,"Enregistrement effectué.")
        return redirect("manage",kind)
    return render(r,"ged/utilisateurs_manage.html" if users else "ged/dossiers_manage.html",{"form":form,"items":Utilisateur.objects.all() if users else Dossier.objects.select_related("service")})

@login_required
def journal(r):
    require(admin(r.user))
    rows=JournalAudit.objects.select_related("utilisateur","document")
    if r.GET.get("export")=="csv":
        response=HttpResponse(content_type="text/csv; charset=utf-8-sig")
        response["Content-Disposition"]='attachment; filename="journal-goldenged.csv"'
        response.write("\ufeff")
        writer=csv.writer(response,delimiter=";")
        writer.writerow(["Horodatage","Utilisateur","Référence","Action","Détails","IP"])
        for row in rows.iterator():
            values=[row.date_heure.isoformat(),row.utilisateur or "Externe",row.document.ref_doc if row.document else "",row.action,row.details_action,row.adresse_ip or ""]
            writer.writerow(["'"+str(v) if str(v).lstrip().startswith(("=","+","-","@")) else v for v in values])
        return response
    return render(r,"ged/journal_audit.html",{"rows":Paginator(rows,50).get_page(r.GET.get("page"))})
