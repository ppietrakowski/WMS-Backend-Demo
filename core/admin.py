from django.contrib import admin
from .models import *
# Register your models here.
admin.site.register(ProductCode)
from django.utils.html import format_html

admin.site.register(ProductInContainer)
admin.site.register(StorageUnit)
admin.site.register(Dropzone)
admin.site.register(ProductCodeMapping)
admin.site.register(DropzoneTime)
admin.site.register(ProductCategory)

@admin.register(ProductImage)
class YourImageAdmin(admin.ModelAdmin):
    list_display = ['title', 'image_preview']
    search_fields = ['title']
    
    # Optional Image Preview
    def image_preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="height: 50px;" />', obj.image.url)
        return "No image"
    image_preview.short_description = "Preview"