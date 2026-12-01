from contextlib import closing
from django.db import DatabaseError, transaction
import tempfile
from datetime import timedelta
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase,override_settings
from django.urls import reverse
from django.utils import timezone
from .models import Document,JournalAudit,Partage,Utilisateur
from .services import visible

class ParcoursGED(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.storage=tempfile.TemporaryDirectory()
        cls.override=override_settings(MEDIA_ROOT=cls.storage.name,DEBUG=True,PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
        cls.override.enable()
        super().setUpClass()
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls.override.disable()
        cls.storage.cleanup()
    @classmethod
    def setUpTestData(cls):
        call_command("seed_ged",verbosity=0)
    def setUp(self):
        self.admin=Utilisateur.objects.get(username="admin")
        self.agent=Utilisateur.objects.get(username="consultant1")
        self.doc=Document.objects.get(niveau_confidentialite="CONFIDENTIEL")
        self.client.force_login(self.admin)
    def action(self,op,data=None):
        return self.client.post(reverse("action",args=[self.doc.pk,op]),data or {})
    def test_ecrans(self):
        for name,args in [("dashboard",[]),("explorer",[]),("detail",[self.doc.pk]),("upload",[]),("edit",[self.doc.pk]),("journal",[]),("manage",["dossiers"]),("manage",["utilisateurs"])]:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name,args=args)).status_code,200)
        self.assertContains(self.client.get(reverse("journal")+"?export=csv"),"Horodatage")
    def test_confidentialite_et_partage(self):
        self.client.force_login(self.agent)
        self.assertFalse(visible(self.agent).filter(pk=self.doc.pk).exists())
        self.assertEqual(self.client.get(reverse("detail",args=[self.doc.pk])).status_code,404)
        grant=Partage.objects.create(document=self.doc,type_partage="INTERNE_USER",destinataire_user=self.agent,emetteur=self.admin,droit_acces="LECTURE")
        url=reverse("file",args=[self.doc.pk,self.doc.versions.first().pk])
        with closing(self.client.get(url)) as response:
            self.assertEqual(response.status_code,200)
            self.assertTrue(b"".join(response.streaming_content).startswith(b"%PDF-"))
        self.assertEqual(self.client.get(url+"?telecharger=1").status_code,403)
        grant.est_actif=False
        grant.save()
        self.assertEqual(self.client.get(url).status_code,404)
    def test_cycle_et_integrite(self):
        self.action("version",{"num_version":"v1.1","fichier":SimpleUploadedFile("r.pdf",b"%PDF-1.4\nrevision")})
        self.assertEqual(self.doc.versions.count(),2)
        self.action("intermediaire")
        self.assertEqual(self.action("version").status_code,403)
        self.assertEqual(self.client.get(reverse("edit",args=[self.doc.pk])).status_code,403)
        self.action("definitif")
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.statut_cycle_vie,"DEFINITIF")
        self.action("integrite")
        self.assertIn("conforme",JournalAudit.objects.first().details_action)
    def test_alteration(self):
        # Seule la version créée par ce test est modifiée sur disque.
        self.action("version",{"num_version":"v9.0","fichier":SimpleUploadedFile("r.pdf",b"%PDF-1.4\noriginal")})
        with open(self.doc.versions.first().fichier.path,"ab") as stream:
            stream.write(b"changed")
        self.action("definitif")
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.statut_cycle_vie,"ACTIF")
        self.action("integrite")
        self.assertIn("altération",JournalAudit.objects.first().details_action)
    def test_externe(self):
        self.action("partage",{"type_partage":"LIEN_EXTERNE","droit_acces":"LECTURE","date_expiration":(timezone.now()+timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"),"password":"demo-test"})
        share=self.doc.partages.get()
        url=reverse("external",args=[share.token_lien])
        self.client.logout()
        self.assertNotContains(self.client.get(url),self.doc.titre_doc)
        self.assertEqual(self.client.get(url+"?fichier=lecture").status_code,403)
        self.assertContains(self.client.post(url,{"password":"demo-test"}),self.doc.titre_doc)
        with closing(self.client.get(url+"?fichier=lecture")) as response:
            self.assertEqual(response.status_code,200)
            self.assertTrue(b"".join(response.streaming_content).startswith(b"%PDF-"))
        self.assertEqual(self.client.get(url+"?fichier=telecharger").status_code,403)
        share.date_expiration=timezone.now()
        share.save()
        self.assertEqual(self.client.get(url+"?fichier=lecture").status_code,404)
    def test_seed_rejouable(self):
        call_command("seed_ged")
        self.assertEqual(Document.objects.count(),5)
    def test_import_et_recherche(self):
        self.client.force_login(self.agent)
        folder=self.agent.service.dossiers.first()
        result=self.client.post(reverse("upload"),{"titre_doc":"Dossier témoin","niveau_confidentialite":"RESTREINT","categorie":self.doc.categorie_id,"dossier":folder.pk,"date_document":"2024-02-29","fichier":SimpleUploadedFile("preuve.pdf",b"%PDF-1.4\nTest")})
        self.assertEqual(result.status_code,302)
        doc=Document.objects.get(titre_doc="Dossier témoin")
        self.assertEqual(doc.date_fin_conservation.isoformat(),"2029-02-28")
        self.assertContains(self.client.get(reverse("explorer"),{"q":doc.ref_doc,"service":folder.service_id}),doc.titre_doc)
        self.assertEqual(self.client.get(reverse("journal")).status_code,403)

    def test_archive_et_audit_proteges_en_base(self):
        archive = Document.objects.get(statut_cycle_vie="DEFINITIF")
        with self.assertRaises(DatabaseError), transaction.atomic():
            Document.objects.filter(pk=archive.pk).update(titre_doc="Changement")
        with self.assertRaises(DatabaseError), transaction.atomic():
            JournalAudit.objects.all().update(details_action="Changement")
