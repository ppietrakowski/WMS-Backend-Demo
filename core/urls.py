from .views import *
from django.urls import path, include
from rest_framework.routers import DefaultRouter
router = DefaultRouter()
router.register(r'images', ProductImageViewSet, basename='image')


urlpatterns = [
    path('', include(router.urls)),
    path('token/', CookieTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('token/refresh/', CookieTokenRefreshView.as_view(), name='token_refresh_view'),
    path('logout/', CookieLogoutView.as_view(), name='logout'),
    path('authuser/', CurrentUserView.as_view(), name='authuser'),
    path('move-dropzone/', MoveDropzone.as_view(), name='move-dropzone'),
    path('add-items-container/', AddItemsContainer.as_view(), name='add-items-container'),
    path('get-container-products/', ContainerProducts.as_view(), name='get_receive_products'),
    path('create-product/', CreateProduct.as_view(), name='create-product'),

    path('clear-container/', ClearContainer.as_view(), name='clear-container'),
    path('image/<str:product_id>/<int:index>/', ProductImageRetrieveView.as_view(), name='get-image'),
    path('products/', ProductListView.as_view(), name='get-product-list'),
    path('get-front-image/<str:product_id>/', FrontPictureView.as_view(), name='get-front-image')
]

