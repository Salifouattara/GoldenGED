from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import Document,Dossier,Partage,Utilisateur
from .services import archivist

class DocumentForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ["titre_doc","description","mots_cles","date_document","niveau_confidentialite","dossier","categorie"]
        labels = {"titre_doc":"Titre du document","mots_cles":"Mots-clés","date_document":"Date du document","niveau_confidentialite":"Confidentialité","categorie":"Catégorie"}
        widgets = {"date_document":forms.DateInput(format="%Y-%m-%d",attrs={"type":"date"}),"description":forms.Textarea(attrs={"rows":3})}
    def __init__(self,*args,user,**kwargs):
        super().__init__(*args,**kwargs)
        if not archivist(user):
            self.fields["dossier"].queryset = Dossier.objects.filter(service=user.service)
    def clean_date_document(self):
        value = self.cleaned_data["date_document"]
        if value.year>9900:
            raise ValidationError("Date hors plage.")
        return value

class UploadForm(DocumentForm):
    fichier = forms.FileField(help_text="PDF, JPEG, PNG ou WebP · 25 Mo maximum")

class RevisionForm(forms.Form):
    fichier = forms.FileField()
    num_version = forms.RegexField(regex=r"^v[0-9]+\.[0-9]+$",max_length=15,label="Version",help_text="Par exemple v1.1")
    commentaire_version = forms.CharField(max_length=255,required=False,label="Note de révision")

class ShareForm(forms.ModelForm):
    password = forms.CharField(required=False,widget=forms.PasswordInput,label="Mot de passe du lien")
    class Meta:
        model = Partage
        fields = ["type_partage","droit_acces","destinataire_user","destinataire_service","date_expiration"]
        widgets = {"date_expiration":forms.DateTimeInput(attrs={"type":"datetime-local"})}
    def clean(self):
        values = super().clean()
        kind = values.get("type_partage")
        expires = values.get("date_expiration")
        if expires and expires<=timezone.now():
            raise ValidationError("Sélectionnez une expiration future.")
        if kind=="LIEN_EXTERNE" and (not expires or values.get("droit_acces")=="MODIFICATION"):
            raise ValidationError("Un lien externe exige une expiration et un droit de lecture ou téléchargement.")
        for key,target in [("destinataire_user","INTERNE_USER"),("destinataire_service","INTERNE_SERVICE")]:
            if kind==target and not values.get(key):
                self.add_error(key,"Destinataire obligatoire.")
            if kind!=target:
                values[key]=None
        return values

class FolderForm(forms.ModelForm):
    class Meta:
        model = Dossier
        fields = ["nom_doss","service","dossier_parent","description"]
    def clean(self):
        values = super().clean()
        parent = values.get("dossier_parent")
        if parent and parent.service != values.get("service"):
            self.add_error("dossier_parent","Le parent doit appartenir au même service.")
        return values

class UserForm(UserCreationForm):
    class Meta:
        model = Utilisateur
        fields = ["username","first_name","last_name","matricule","email","telephone","service","role"]
