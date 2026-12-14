from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers


class CreateUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True, style={'input_type': 'password'}
    )

    class Meta:
        model = get_user_model()
        fields = ('username', 'password', 'first_name', 'last_name')

    def validate_password(self, value):
        user_model = get_user_model()
        initial = self.initial_data if isinstance(self.initial_data, dict) else {}
        temp_user = user_model(
            username=initial.get('username', ''),
            first_name=initial.get('first_name', ''),
            last_name=initial.get('last_name', ''),
        )
        try:
            validate_password(value, user=temp_user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))
        return value

    def create(self, validated_data):
        password = validated_data.pop('password')
        user = get_user_model().objects.create_user(
            password=password, **validated_data
        )
        return user
