from rest_framework.serializers import ModelSerializer
from rest_framework.exceptions import ValidationError

from apps.accounts.models import RoisumUser


class UserSerializer(ModelSerializer):
    class Meta:
        model = RoisumUser
        fields = ['id','first_name', 'last_name', 'email', 'bio','phone_number','profile_pic']
        read_only_fields = ['email'] 

    def validate(self, attrs):
        if self.instance and 'email' in self.initial_data and self.initial_data['email'] != self.instance.email:
            raise ValidationError({'email': 'Your sign-in email cannot be changed here.'})
        return attrs
