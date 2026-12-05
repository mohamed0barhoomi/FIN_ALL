from django.shortcuts import get_object_or_404
from rest_framework import generics

from .models import ClientProfile, normalize_phone
from .serializers import ClientProfileSerializer


class ClientProfileCreateView(generics.CreateAPIView):
    """Créer un profil client (téléphone unique)."""

    serializer_class = ClientProfileSerializer


class ClientProfileByPhoneView(generics.RetrieveAPIView):
    """Retrouver un profil client par son numéro de téléphone."""

    serializer_class = ClientProfileSerializer
    queryset = ClientProfile.objects.all()

    def get_object(self):
        return get_object_or_404(self.get_queryset(), phone=normalize_phone(self.kwargs["phone"]))
