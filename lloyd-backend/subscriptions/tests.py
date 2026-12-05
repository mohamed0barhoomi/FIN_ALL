import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from accounts.models import ClientProfile
from claims.models import DemoClaim
from offers.tests import SeededTestCase

from .models import DEMO_LABEL, ContactRequest, DemoContract, Notification

PRODUCT = "pr-biat-assurance-auto-particuliers"
TMP_MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class DemoFlowTests(SeededTestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        super().setUp()
        self.profile = ClientProfile.objects.create(phone="20333444", full_name="Amel", region="Sfax", activity="couturière", income_frequency="irregular")

    def contact(self, **changes):
        data = {"phone": "20333444", "product_id": PRODUCT, "preferred_time": "matin", "consent_given": True, **changes}
        return self.api.post("/api/contact-requests/", data, format="json")

    def test_contact_request_requires_consent_profile_and_product(self):
        self.assertEqual(self.contact(consent_given=False).status_code, 400)
        self.assertEqual(self.contact(phone="29999999").status_code, 400)
        self.assertEqual(self.contact(product_id="inconnu").status_code, 400)
        self.assertEqual(self.contact(agency_id="inconnue").status_code, 400)

    def test_contact_request_creates_notification(self):
        r = self.contact(agency_id="ag-biat-agence-bizerte")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["status"], "new")
        self.assertIn("n'est pas transmise", r.data["message_for_client"])
        self.assertEqual(Notification.objects.filter(client=self.profile).count(), 1)

    def test_full_demo_flow(self):
        req = ContactRequest.objects.get(pk=self.contact().data["id"])
        req.status = ContactRequest.Status.CONTACTED
        req.save()
        req.status = ContactRequest.Status.ACCEPTED
        req.save()
        contract = DemoContract.objects.get(contact_request=req)
        self.assertEqual(contract.reference, f"DEMO-{contract.pk:05d}")
        req.save()  # pas de second contrat
        self.assertEqual(DemoContract.objects.count(), 1)

        photo = SimpleUploadedFile("constat.png", b"\x89PNG\r\n\x1a\nfake", content_type="image/png")
        r = self.api.post("/api/demo-claims/", {
            "phone": "20333444", "contract_id": contract.pk, "claim_type": "Accident", "incident_date": "2026-12-01",
            "description": "Choc à l'arrière", "photo": photo}, format="multipart")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["demo_label"], DEMO_LABEL)
        claim = DemoClaim.objects.get()
        claim.status = DemoClaim.Status.UNDER_REVIEW
        claim.save()

        space = self.api.get("/api/clients/20333444/space/").data
        self.assertEqual(space["demo_label"], DEMO_LABEL)
        self.assertEqual(len(space["contact_requests"]), 1)
        self.assertEqual(space["demo_contracts"][0]["claims"][0]["status"], "under_review")
        self.assertTrue(space["demo_contracts"][0]["claim_steps"])
        kinds = [n["kind"] for n in space["notifications"]]
        self.assertEqual(kinds.count("contact_request"), 3)
        self.assertIn("demo_contract", kinds)
        self.assertEqual(kinds.count("demo_claim"), 2)
        self.assertEqual(space["unread_notifications"], len(kinds))

        r = self.api.post("/api/clients/20333444/notifications/read/")
        self.assertEqual(r.data["marked_read"], len(kinds))
        self.assertEqual(self.api.get("/api/clients/20333444/space/").data["unread_notifications"], 0)

    def test_claim_on_someone_elses_contract_is_refused(self):
        req = ContactRequest.objects.get(pk=self.contact().data["id"])
        req.status = ContactRequest.Status.ACCEPTED
        req.save()
        ClientProfile.objects.create(phone="20555666", full_name="Autre", region="Tunis", activity="x", income_frequency="monthly")
        r = self.api.post("/api/demo-claims/", {"phone": "20555666", "contract_id": req.contract.pk, "claim_type": "Vol",
                                               "incident_date": "2026-12-01", "description": "x"}, format="multipart")
        self.assertEqual(r.status_code, 400)

    def test_space_unknown_phone(self):
        self.assertEqual(self.api.get("/api/clients/29999999/space/").status_code, 404)

    def test_admin_action_creates_contract(self):
        from django.contrib.admin.sites import site
        from .admin import mark_accepted
        self.contact()
        mark_accepted(site._registry[ContactRequest], None, ContactRequest.objects.all())
        self.assertEqual(DemoContract.objects.count(), 1)


class SeedDemoTests(SeededTestCase):
    def test_seed_demo_is_idempotent_and_complete(self):
        from io import StringIO
        from django.core.management import call_command
        call_command("seed_demo", stdout=StringIO())
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(ClientProfile.objects.filter(phone__startswith="+2161000000").count(), 3)
        self.assertEqual(ContactRequest.objects.count(), 3)
        self.assertEqual(DemoContract.objects.count(), 1)
        self.assertEqual(DemoClaim.objects.count(), 1)
