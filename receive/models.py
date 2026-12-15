from django.db import models
from core.models import ProductCode, StorageUnit
from django.contrib.auth.models import User

# Create your models here.
class InboundShipmentID(models.Model):
    id = models.CharField(max_length=12, primary_key=True)
    date_issued = models.DateField()



class ReceiveProblemSolveCode(models.Model):
    class Reason(models.IntegerChoices):
        DAMAGED = 0
        DAMAGED_CODE = 1
        OVERFLOW = 2

    psr = models.CharField(max_length=12, primary_key=True)
    ship = models.ForeignKey(InboundShipmentID, on_delete=models.CASCADE)
    by_whom = models.ForeignKey(User, on_delete=models.CASCADE)
    reason = models.IntegerField(choices=Reason, default=Reason.DAMAGED)


class PSRCodePool(models.Model):
    psr = models.CharField(max_length=12, primary_key=True)

class Order(models.Model):
    id = models.CharField(max_length=12, primary_key=True)

class OrderProduct(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE)
    product = models.ForeignKey(ProductCode, on_delete=models.PROTECT)
    count = models.IntegerField()
    count_picked = models.IntegerField()

class ShipContainer(models.Model):
    linked_product_order = models.ForeignKey(OrderProduct, on_delete=models.CASCADE, related_name='picked_products')
    count = models.IntegerField()
    product = models.ForeignKey(ProductCode, on_delete=models.PROTECT)
    container = models.ForeignKey(StorageUnit, on_delete=models.PROTECT)

class PickTask(models.Model):
    user_assigned = models.ForeignKey(User, on_delete=models.CASCADE)
    date_created = models.DateTimeField()
    from_location = models.ForeignKey(StorageUnit, on_delete=models.PROTECT)
    count = models.IntegerField()
    