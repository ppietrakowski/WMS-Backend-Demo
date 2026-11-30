from django.shortcuts import render
from django.shortcuts import render
from rest_framework.views import *
from rest_framework.request import HttpRequest
from rest_framework.serializers import ModelSerializer
from .models import *
from rest_framework import serializers
from django.contrib.auth.models import User, Group
from core.models import *

from django.shortcuts import get_object_or_404
from functools import reduce
from rest_framework.permissions import IsAuthenticated
from .models import *
from django.db.models import Sum
# Create your views here.

class StartStowSession(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        with transaction.atomic():
            containers = request.data['containers']

            for i in containers:
                StowSessionContainer.objects.get_or_create(defaults={
                    'container_id': i,
                    'user': request.user 
                })  

            return Response({'stow_containers': len(containers)})

        return Response(status=status.HTTP_403_FORBIDDEN)

class GetStowSession(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request: HttpRequest):
        containers =[i.container.id for i in StowSessionContainer.objects.filter(user=request.user)]
        return Response({'containers': containers})


class ValidateProductInContainer(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: HttpRequest):

        product, container = request.data['product_code'], request.data['container']
        product = ProductCodeMapping.objects.get(code=product).product
        products = ProductInContainer.objects.filter(container_id=container, product=product)

        if not products.exists():
            return Response(status=status.HTTP_403_FORBIDDEN)

        p = products.first().product
        return Response({'product': {
            'id': p.id,
            'name': p.name,
            'weight': p.weight,
            'damaged': products.first().damaged,
            'count': products.first().count
        }})


class MoveStowContainers(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        containers, dropzone = request.data['containers'], request.data['dropzone']
        StowSessionContainer.objects.filter(container_id__in=containers).delete()
        cnts = StorageUnit.objects.filter(id__in=containers).select_for_update()
        for c in cnts:
            c.dropzone = Dropzone.objects.get(pk=dropzone)
            c.save()

        return Response()

class StowError(Exception):
    def __init__(self, reason):
        self.reason = reason

class StowProductInfo(serializers.Serializer):
    id = serializers.CharField(min_length=10, max_length=13)
    count = serializers.IntegerField()

class StowItemEndPointData(serializers.Serializer):
    products = StowProductInfo(many=True)
    container = serializers.CharField(min_length=12, max_length=12)
    target_bin = serializers.CharField(min_length=12, max_length=12)

class StowItem(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            with transaction.atomic():
                self._products = ProductInContainer.objects.select_for_update() 
                return self._stow_selected_products(request)
        except StowError as e:
            self._products = []
            return Response({'reason': e.reason}, status = status.HTTP_403_FORBIDDEN)
        

    def _stow_selected_products(self, request):
        data = StowItemEndPointData(data=request.data)

        if not data.is_valid():
            raise StowError(reason='invalid-data')

        source_container, destination_container_id = data.validated_data['container'], data.validated_data['target_bin']
        products = data.validated_data['products']
        
        for p in products:
            self._stow_product(source_container, destination_container_id, p)

        return Response(status=status.HTTP_200_OK)


    def _stow_product(self, source_container, destination_container_id, product):
        pr = ProductCode.objects.filter(id=product['id'])
        id = product['id']

        if not pr.exists():
            raise StowError(reason='product-not-available')
        
        count = int(product['count'])

        source_container_objects = self.get_container_items(container=source_container, product=id)

        if source_container_objects.count < count:
            raise StowError(reason='count-more-than-available')

        dest_container = StorageUnit.objects.get(pk=destination_container_id)
  
        if not dest_container.can_store_weight(count * pr.first().weight):
            raise StowError(reason='weight-limit-reached')

        if not dest_container.dropzone and source_container_objects.damaged != dest_container.stores_damaged_items:
            raise StowError(reason='mismatch-damage-location')

        try:
            p = self.get_container_items(container=destination_container_id, product=id)
            p.count += count
            p.save()
        except ProductInContainer.DoesNotExist:
            if dest_container.has_reached_sku_limit():
                raise StowError(reason='reach-sku-limit')
            
            ProductInContainer.objects.create(product_id=id, count=count, damaged=source_container_objects.damaged, container_id=destination_container_id)

        source_container_objects.count -= count
        if source_container_objects.count <= 0:
            source_container_objects.delete()
        else:
            source_container_objects.save()

        return Response(status=status.HTTP_200_OK)
        
    def get_container_items(self, container: str, product: str):
        return self._products.get(product_id=product, container_id=container)


class EndStowSession(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            self._try_post(request)
        except StowError as e:
            return Response({'reason': e.reason, 'type': 'error'}, status=status.HTTP_400_BAD_REQUEST) 
        
    def _try_post(self, request):
        with transaction.atomic():
            count_missing = 0
            objs = StowSessionContainer.objects.filter(user=request.user)

            for o in objs:
                products = ProductInContainer.objects.filter(container = o.container)

                if not products.exists():
                    continue

                count_missing += products.aggregate(count = Sum("count", outputField=models.IntegerField(), default=0))['count']

                if count_missing >= 4:
                    raise StowError(reason='Too many products not stowed')

                location = StorageUnit.get_amnesty_sellable_container()

                if products.first().damaged:
                    location = StorageUnit.get_amnesty_unsellable_container()

                for p in products:
                    loc = location.items.all().filter(product=p.product)
                    if loc.exists():
                        loc.count += p.count
                        p.delete()
                        loc.save()
                    else:
                        p.container = location
                        p.save()

            objs.delete()

        return Response(status=status.HTTP_200_OK)
