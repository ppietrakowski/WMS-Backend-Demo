from django.shortcuts import render
from rest_framework.views import *
from rest_framework.request import HttpRequest
from rest_framework.serializers import ModelSerializer
from .models import *

from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from wms import settings
from django.http import HttpRequest
from rest_framework.permissions import IsAuthenticated, AllowAny, IsAuthenticatedOrReadOnly
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from .models import *
from rest_framework import serializers
from django.contrib.auth.models import User, Group
from rest_framework import serializers
from .models import *
from django.db.models import Sum
from rest_framework import viewsets
from rest_framework.parsers import MultiPartParser, FormParser

from django.http import FileResponse

class ReceiveItem:
    id = ''
    name = ''
    count = 1
    damaged = False

    def __init__(self, id, name, current_count, damaged):
        self.id = id
        self.name = name
        self.count = current_count
        self.damaged = damaged


class ReceiveItemSerializer(serializers.Serializer):
    id = serializers.CharField(max_length=12, min_length=10)
    name = serializers.CharField(max_length=64, min_length=10)
    count = serializers.IntegerField(min_value=1)
    damaged = serializers.BooleanField()


PREFIXES = ('ts', 'cs', 'plt', 'bin', 'sz', 'sh')

def is_valid_container_type(id: str):
    if 'AMNESTYUNSEL' == id:
        return True

    if 'AMNESTYDESEL' == id:
        return True
    
    return id.startswith(PREFIXES)

class CookieTokenObtainPairView(TokenObtainPairView):
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        access_token = serializer.validated_data.get('access')
        refresh_token = serializer.validated_data.get('refresh')

        response = Response({'message': 'Login successful'}, status=status.HTTP_200_OK)

        # CRITICAL: Attach cookies to response
        response.set_cookie(
            key=settings.SIMPLE_JWT['AUTH_COOKIE_ACCESS'],
            value=access_token,
            httponly=settings.SIMPLE_JWT['AUTH_COOKIE_HTTP_ONLY'],
            samesite=settings.SIMPLE_JWT['AUTH_COOKIE_SAMESITE'],
            secure=settings.SIMPLE_JWT['AUTH_COOKIE_SECURE'],
            path='/',
        )
        response.set_cookie(
            key=settings.SIMPLE_JWT['AUTH_COOKIE_REFRESH'],
            value=refresh_token,
            httponly=settings.SIMPLE_JWT['AUTH_COOKIE_HTTP_ONLY'],
            samesite=settings.SIMPLE_JWT['AUTH_COOKIE_SAMESITE'],
            secure=settings.SIMPLE_JWT['AUTH_COOKIE_SECURE'],
            path='/',
        )
        return response


class CookieTokenRefreshView(TokenRefreshView):
    def post(self, request: HttpRequest, *args, **kwargs):
        # get last known refresh_token
        refresh_token = request.COOKIES.get(settings.SIMPLE_JWT['AUTH_COOKIE_REFRESH'])

        # Assign it to request.data so SimpleJWT's serializer can validate it
        if refresh_token:
            request.data['refresh'] = refresh_token

        serializer = self.get_serializer(data=request.data)
        response_data = self.validate_refresh_request(serializer)
        
        # Extract new refresh token
        new_refresh = response_data.pop('refresh', None)

        response = Response(response_data, status=status.HTTP_200_OK)

        # Update the HttpOnly cookie with rotated refresh token if applicable
        if new_refresh:
            response.set_cookie(
                key=settings.SIMPLE_JWT['AUTH_COOKIE_REFRESH'],
                value=new_refresh,
                httponly=settings.SIMPLE_JWT['AUTH_COOKIE_HTTP_ONLY'],
                samesite=settings.SIMPLE_JWT['AUTH_COOKIE_SAMESITE'],
                secure=settings.SIMPLE_JWT['AUTH_COOKIE_SECURE'],  # Set to True in production (HTTPS)
                path='/',
            )

        return response

    def validate_refresh_request(self, serializer):
        try:
            serializer.is_valid(raise_exception=True)
            return serializer.validated_data
        except TokenError as e:
            raise InvalidToken(e.args[0])


class CookieLogoutView(APIView):
    def post(self, request):
        response = Response({'message': 'Logged out'}, status=status.HTTP_200_OK)
        # logout is just removing cookies with token
        response.delete_cookie(settings.SIMPLE_JWT['AUTH_COOKIE_ACCESS'])
        response.delete_cookie(settings.SIMPLE_JWT['AUTH_COOKIE_REFRESH'])
        return response


def get_user_roles(user: User):
    if user.is_superuser:
        return [str(i) for i in Group.objects.all()]
    
    return [str(i) for i in user.groups.all()]


class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: HttpRequest):
        user = request.user
        roles = get_user_roles(user)

        return Response({
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'is_staff': user.is_staff,
            'roles': roles
        })


class MoveDropzone(APIView):
    def post(self, request):
        containers, dropzone = request.data['containers'], request.data['dropzone']
        dz = Dropzone.objects.filter(pk=dropzone)

        if not dz.exists():
            return Response(status=status.HTTP_403_FORBIDDEN)
            

        for container in containers:
            c = StorageUnit.objects.filter(pk=container)

            if c.exists():
                c = c.first()
                c.dropzone = dz.first()
                c.save()
        
        return Response(status=status.HTTP_200_OK)

# Structure just to validate for exisiting properties of add-items-container endpoint
class AddItemContainerSerializer(serializers.Serializer):
    class Child(serializers.Serializer):
        product = serializers.CharField(max_length=13, min_length=10)
        count = serializers.IntegerField()
        damaged = serializers.BooleanField(default=False, required=False, allow_null=True)

    products = Child(many=True, required=False, allow_empty=True, default=list)         
    container = serializers.CharField(min_length=10, max_length=12)

    def validate(self, attrs):
        if not is_valid_container_type(attrs['container']): 
            raise serializers.ValidationError('Not container type')

        return super().validate(attrs)


class AddItemsContainer(APIView):
    def put(self, request):
        serializer = AddItemContainerSerializer(data=request.data)

        if not serializer.is_valid():
            return Response({'reason': 'invalid-product-code'}, status=status.HTTP_403_FORBIDDEN)

        try:
            with transaction.atomic():
                return self.try_insert_item(serializer)
        except ProductCode.DoesNotExist:
            return Response({'reason': 'invalid-product-code'}, status=status.HTTP_403_FORBIDDEN)


    def try_insert_item(self, serializer):
        container_id, products = serializer.validated_data['container'], serializer.validated_data['products']
        container, created = StorageUnit.objects.get_or_create(id=container_id)

        for p in products:
            code = ProductCode.objects.get(id=p['product'])

            prod, created = container.items.get_or_create(product = code, defaults = {
                'count': p['count'],
                'container': container,
            })

            if not created:
                prod.count += p['count']

            prod.save()

        prod = container.items
        o = prod.aggregate(count = Sum("count", outputField=models.IntegerField(), default=0))
        return Response({'num_container_objects': o['count']}, status=status.HTTP_200_OK)



class ContainerProducts(APIView):
    def post(self, request: HttpRequest):
        if 'container' not in request.data:
            return Response({'message': 'Provide container', 
                             'type': 'error'}, status.HTTP_404_NOT_FOUND) 

        if not is_valid_container_type(request.data['container']):
            return Response({'message': 'Provide valid container id', 'type': 'error', 'products': [], 'total_count': 0}) 

        container = StorageUnit.objects.get(pk=request.data['container'])
        products = container.items.all() 
        
        if not products.exists():
            return Response({'products': []}) 

        p = []
        total_count = 0
        for i in products:
            total_count += i.count
            p.append({
                'id': i.product.id,
                'name': i.product.name,
                'count': i.count,
                'damaged': i.damaged,
            })

        return Response({'products': p, 'total_count': total_count})


class CreateProduct(APIView):
    def post(self, request: HttpRequest):
        name = request.data['name']
        weight = request.data['weight']
        code, base_code = request.data['id']['code'], request.data['id']['baseCode']

        o, c = ProductCode.objects.get_or_create(id=base_code, defaults={
            'id': base_code,
            'name': name,
            'weight': weight
        })

        ProductCodeMapping.objects.get_or_create(product=o, code=base_code, defaults={
            'product': o,
            'code': base_code
        })

        ProductCodeMapping.objects.get_or_create(product=o, code=code, defaults={
                    'product': o,
                    'code': code
                })
        
        return Response(status=status.HTTP_200_OK)

class ClearContainer(APIView):
    def post(self, request):
        container = request.data['container']
        
        with transaction.atomic():
            containers = StorageUnit.objects.select_for_update()
            ctn = containers.get(id=container)
            items = ctn.items.all()
            items.delete()
                
        return Response()


class ProductImageSerializer(serializers.ModelSerializer):
    # This field will give us the FULL URL to the image
    image_url = serializers.SerializerMethodField()
    
    class Meta:
        model = ProductImage
        fields = ['id', 'title', 'image', 'image_url', 'product_id']
    
    def get_image_url(self, obj):
        request = self.context.get('request')
        if obj.image and request:
            image_url = request.build_absolute_uri(obj.image.url)
            image_url = f'https://{image_url[image_url.find('://') + 3:]}'
            return image_url
        return None
    
    def create(self, validated_data):
        """Override create to ensure request context is passed"""
        # Just pass through to default create
        return super().create(validated_data)


class ProductImageViewSet(viewsets.ModelViewSet):
    queryset = ProductImage.objects.all()
    serializer_class = ProductImageSerializer
    
    # These parsers are needed for file uploads (POST/PUT/PATCH)
    parser_classes = [MultiPartParser, FormParser]
    
    # For Production
    def get_serializer_context(self):
        """Pass request to serializer for building full URLs"""
        context = super().get_serializer_context()
        print(context.values())
        context['request'] = self.request
        return context


class ProductImageRetrieveView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, product_id, index):
        images = ProductImage.objects.filter(product_id = product_id)
        
        i = images[index]
        
        if i.image and request:
            image_url = request.build_absolute_uri(i.image.url)
            image_url = f'https://{image_url[image_url.find('://') + 3:]}'
            
            return Response({'image_url': image_url})
        return Response()

class ProductListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        products = []
        for p in ProductCode.objects.all():
            images = ProductImage.objects.filter(product = p)
                    
            i = images[0]
            image_url = ''

            if i.image and request:
                image_url = request.build_absolute_uri(i.image.url)
                image_url = f'https://{image_url[image_url.find('://') + 3:]}'

            containers = StorageUnit.objects.filter(id__startswith='bin')

            has_product = False

            for c in containers:
                has_product = c.items.filter(product=p).exists()
                if has_product:
                    break

            products.append({
                'id': p.id,
                'name': p.name,
                'price': p.price,
                'weight': p.weight,
                'category': p.category,
                'front_image_url': image_url,
                'available': has_product,
            })
        return Response({'products': products})

class FrontPictureView(View):

    def get(self, request, product_id):
        pr = ProductCodeMapping.objects.get(code=product_id).product

        images = ProductImage.objects.filter(product = pr)
                
        i = images[0]
        file = open(i.image.path, 'rb')
        response = FileResponse(file)
        return response
