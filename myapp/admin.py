from django.contrib import admin
from .models import Category, Drink, Topping, Customer, Order, OrderItem

admin.site.register(Category)
admin.site.register(Drink)
admin.site.register(Topping)
admin.site.register(Customer)
admin.site.register(Order)
admin.site.register(OrderItem)
