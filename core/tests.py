from django.test import TestCase
from .models import * 
from .views import * 
from rest_framework.test import APITestCase
from django.urls import reverse
        
class MoveDropzoneTestCase(APITestCase):
    def setUp(self):
        container = StorageUnit.objects.create(id='tsTest000000')
        self.containers = [container.id]
        self.valid_dropzone = Dropzone.objects.create(id='dz-P1-Trans1')

    def test_fails_when_dropzone_does_not_exist(self):
        try:
            response = self.client.post(reverse('move-dropzone'), data = {
                'containers': self.containers,
                'dropzone': 'dz-P1-Trans2'
            })

            self.assertNotEqual(response.status_code, status.HTTP_200_OK)
        except Dropzone.DoesNotExist:
            self.fail('Should not raise internal server error')


class AddContainerItemTestCase(APITestCase):
    def setUp(self):
        self._page = 'add-items-container'
        self._valid_container = StorageUnit.objects.create(id='tsDMGabcXYZ0')

    def test_creates_container_when_noexistent(self):
        response = self.client.put(reverse(self._page), data = {
            'products': [],
            'container': 'tsDMGabcXYZ1'
        }, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_returns_fail_reason_when_provide_unexisting_product_code(self):
        response = self.client.put(reverse(self._page), data = {
            'products': [{'product': 'X00123456789', 'count': 1}],
            'container': self._valid_container.id,
        }, format='json')


        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data['reason'], 'invalid-product-code')

    def test_adds_item_to_container_when_provide_existing_product_code(self):
        ProductCode.objects.create(id='X00123456789', name='Test')

        response = self.client.put(reverse(self._page), data = {
            'products': [{'product': 'X00123456789', 'count': 1}],
            'container': self._valid_container.id,
        }, format='json')


        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['num_container_objects'], 1)

        response = self.client.put(reverse(self._page), data = {
            'products': [{'product': 'X00123456789', 'count': 4}],
            'container': self._valid_container.id,
        }, format='json')
        

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['num_container_objects'], 5)

    def test_adding_invalid_product_alongside_with_valid_products_does_recover_back_to_previous_state_empty(self):
        ProductCode.objects.create(id='X00123456789', name='Test')
        response = self.client.put(reverse(self._page), data = {
            'products': [{'product': 'X00123456789', 'count': 1}, {'product': 'X0012345678A', 'count': 1}],
            'container': self._valid_container.id,
        }, format='json')
       
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        
        # was empty before operation
        self.assertFalse(self._valid_container.items.exists())

    def test_adding_invalid_product_alongside_with_valid_products_does_recover_back_to_previous_state_any(self):
        ProductCode.objects.create(id='X00123456789', name='Test')

        self._valid_container.items.get_or_create(product_id='X00123456789')

        response = self.client.put(reverse(self._page), data = {
            'products': [{'product': 'X00123456789', 'count': 1}, {'product': 'X0012345678A', 'count': 1}],
            'container': self._valid_container.id,
        }, format='json')

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        
        # was not empty before operation
        self.assertTrue(self._valid_container.items.exists())
        self.assertEqual(len(self._valid_container.items.all()), 1)
        self.assertEqual(self._valid_container.items.first().count, 1)
