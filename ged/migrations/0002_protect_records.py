from django.db import migrations

# Même une mise à jour en masse via l'ORM passe par ces contrôles.
def rules(vendor):
    # La seule transition admise sur une archive intermédiaire est le scellage.
    fields = ("id","ref_doc","titre_doc","description","mots_cles","date_document",
              "niveau_confidentialite","date_fin_conservation","date_creation",
              "dossier_id","categorie_id","proprietaire_id")
    neq = "IS NOT" if vendor == "sqlite" else "IS DISTINCT FROM"
    changed = " OR ".join(f"NEW.{field} {neq} OLD.{field}" for field in fields)
    locked = "OLD.statut_cycle_vie <> 'ACTIF'"
    return [
        ("audit_update","ged_journalaudit","UPDATE","1=1"),
        ("audit_delete","ged_journalaudit","DELETE","1=1"),
        ("doc_delete","ged_document","DELETE",locked),
        ("doc_update","ged_document","UPDATE",f"{locked} AND (OLD.statut_cycle_vie <> 'INTERMEDIAIRE' OR NEW.statut_cycle_vie <> 'DEFINITIF' OR {changed})"),
        ("version_update","ged_versiondocument","UPDATE","1=1"),
        ("version_delete","ged_versiondocument","DELETE","EXISTS (SELECT 1 FROM ged_document WHERE id=OLD.document_id AND statut_cycle_vie <> 'ACTIF')"),
        ("version_insert","ged_versiondocument","INSERT","EXISTS (SELECT 1 FROM ged_document WHERE id=NEW.document_id AND statut_cycle_vie <> 'ACTIF')"),
    ]

def install(apps,editor):
    vendor=editor.connection.vendor
    for name,table,event,condition in rules(vendor):
        if vendor=="sqlite":
            editor.execute(f"CREATE TRIGGER ged_guard_{name} BEFORE {event} ON {table} WHEN {condition} BEGIN SELECT RAISE(ABORT,'Enregistrement verrouillé'); END")
        elif vendor=="postgresql":
            result="OLD" if event=="DELETE" else "NEW"
            editor.execute(f"""CREATE FUNCTION ged_guard_fn_{name}() RETURNS trigger AS $$
                BEGIN IF {condition} THEN RAISE EXCEPTION 'Enregistrement verrouillé'; END IF;
                RETURN {result}; END; $$ LANGUAGE plpgsql""")
            editor.execute(f"CREATE TRIGGER ged_guard_{name} BEFORE {event} ON {table} FOR EACH ROW EXECUTE FUNCTION ged_guard_fn_{name}()")

def uninstall(apps,editor):
    vendor=editor.connection.vendor
    for name,table,_,_ in rules(vendor):
        if vendor=="sqlite":
            editor.execute(f"DROP TRIGGER ged_guard_{name}")
        elif vendor=="postgresql":
            editor.execute(f"DROP TRIGGER ged_guard_{name} ON {table}")
            editor.execute(f"DROP FUNCTION ged_guard_fn_{name}()")

class Migration(migrations.Migration):
    dependencies=[("ged","0001_initial")]
    operations=[migrations.RunPython(install,uninstall)]
