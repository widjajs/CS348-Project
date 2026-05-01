from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=100)

    class Meta:
        verbose_name_plural = 'categories'
        ordering = ['name']

    def __str__(self):
        return self.name


class Drink(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    base_price = models.DecimalField(max_digits=5, decimal_places=2)
    category = models.ForeignKey(Category, on_delete=models.CASCADE, db_index=True)

    class Meta:
        ordering = ['category', 'name']

    def __str__(self):
        return f'{self.name} ({self.category.name})'


class Topping(models.Model):
    name = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=4, decimal_places=2)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f'{self.name} (+${self.price})'


class Customer(models.Model):
    name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Order(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, db_index=True)
    order_date = models.DateTimeField(auto_now_add=True, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)
    total_price = models.DecimalField(max_digits=8, decimal_places=2, default=0)

    class Meta:
        ordering = ['-order_date']
        indexes = [
            models.Index(
                fields=['status', 'order_date'],
                name='order_status_date_idx',
            ),
        ]

    def __str__(self):
        return f'Order #{self.pk} — {self.customer.name}'


class OrderItem(models.Model):
    SUGAR_CHOICES = [
        ('0%', '0%'),
        ('25%', '25%'),
        ('50%', '50%'),
        ('75%', '75%'),
        ('100%', '100%'),
    ]
    ICE_CHOICES = [
        ('no_ice', 'No Ice'),
        ('less_ice', 'Less Ice'),
        ('regular', 'Regular'),
        ('extra', 'Extra'),
    ]
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items', db_index=True)
    drink = models.ForeignKey(Drink, on_delete=models.CASCADE, db_index=True)
    quantity = models.PositiveIntegerField(default=1)
    sugar_level = models.CharField(max_length=10, choices=SUGAR_CHOICES, default='100%')
    ice_level = models.CharField(max_length=10, choices=ICE_CHOICES, default='regular')
    toppings = models.ManyToManyField(Topping, blank=True)
    subtotal = models.DecimalField(max_digits=8, decimal_places=2, default=0)

    def __str__(self):
        return f'{self.quantity}x {self.drink.name}'
