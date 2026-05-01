import random
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import transaction
from myapp.models import Category, Drink, Topping, Customer, Order, OrderItem


class Command(BaseCommand):
    help = 'Seed the database with sample boba shop data'

    def handle(self, *args, **kwargs):
        with transaction.atomic():
            self.stdout.write('Seeding categories...')
            cat_milk = Category.objects.get_or_create(name='Milk Tea')[0]
            cat_fruit = Category.objects.get_or_create(name='Fruit Tea')[0]
            cat_slush = Category.objects.get_or_create(name='Slush')[0]
            cat_smoothie = Category.objects.get_or_create(name='Smoothie')[0]

            self.stdout.write('Seeding drinks...')
            drinks_data = [
                ('Classic Milk Tea', 'Traditional milk tea with a smooth taste', '4.50', cat_milk),
                ('Taro Milk Tea', 'Creamy taro flavored milk tea', '5.25', cat_milk),
                ('Brown Sugar Boba', 'Rich brown sugar milk tea with boba', '5.75', cat_milk),
                ('Matcha Latte', 'Japanese matcha with creamy milk', '5.50', cat_milk),
                ('Strawberry Fruit Tea', 'Refreshing strawberry tea', '4.75', cat_fruit),
                ('Mango Passion Fruit Tea', 'Tropical mango with passion fruit', '5.00', cat_fruit),
                ('Lychee Green Tea', 'Light lychee flavored green tea', '4.50', cat_fruit),
                ('Mango Slush', 'Frozen mango slush', '5.50', cat_slush),
                ('Strawberry Slush', 'Frozen strawberry slush', '5.25', cat_slush),
                ('Mixed Berry Smoothie', 'Blended mixed berry smoothie', '6.00', cat_smoothie),
            ]
            drinks = []
            for name, desc, price, cat in drinks_data:
                d, _ = Drink.objects.get_or_create(
                    name=name,
                    defaults={'description': desc, 'base_price': Decimal(price), 'category': cat}
                )
                drinks.append(d)

            self.stdout.write('Seeding toppings...')
            toppings_data = [
                ('Tapioca Boba', '0.75'),
                ('Pudding', '0.75'),
                ('Grass Jelly', '0.75'),
                ('Aloe Vera', '0.50'),
                ('Coconut Jelly', '0.50'),
            ]
            toppings = []
            for name, price in toppings_data:
                t, _ = Topping.objects.get_or_create(name=name, defaults={'price': Decimal(price)})
                toppings.append(t)

            self.stdout.write('Seeding customers...')
            customers_data = [
                ('Alice Chen', 'alice@example.com', '555-1001'),
                ('Bob Kim', 'bob@example.com', '555-1002'),
                ('Carol Wang', 'carol@example.com', '555-1003'),
                ('David Lee', 'david@example.com', '555-1004'),
                ('Eva Nguyen', 'eva@example.com', '555-1005'),
            ]
            customers = []
            for name, email, phone in customers_data:
                c, _ = Customer.objects.get_or_create(email=email, defaults={'name': name, 'phone': phone})
                customers.append(c)

            self.stdout.write('Seeding orders...')
            sugar_levels = ['0%', '25%', '50%', '75%', '100%']
            ice_levels = ['no_ice', 'less_ice', 'regular', 'extra']
            statuses = ['pending', 'pending', 'completed', 'completed', 'completed', 'cancelled']

            if Order.objects.count() == 0:
                for i in range(12):
                    customer = random.choice(customers)
                    status = random.choice(statuses)
                    order = Order.objects.create(customer=customer, status=status)
                    total = Decimal('0.00')

                    num_items = random.randint(1, 3)
                    for _ in range(num_items):
                        drink = random.choice(drinks)
                        qty = random.randint(1, 2)
                        item_toppings = random.sample(toppings, random.randint(0, 2))
                        topping_price = sum(t.price for t in item_toppings)
                        subtotal = (drink.base_price + topping_price) * qty

                        item = OrderItem.objects.create(
                            order=order,
                            drink=drink,
                            quantity=qty,
                            sugar_level=random.choice(sugar_levels),
                            ice_level=random.choice(ice_levels),
                            subtotal=subtotal,
                        )
                        item.toppings.set(item_toppings)
                        total += subtotal

                    order.total_price = total
                    order.save()

        self.stdout.write(self.style.SUCCESS('Database seeded successfully!'))
