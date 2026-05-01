from decimal import Decimal
from django.shortcuts import render, get_object_or_404, redirect
from django.db import transaction
from django.db.models import Count, Sum, Avg
from .models import Category, Drink, Topping, Customer, Order, OrderItem


# ---------------------------------------------------------------------------
# Order CRUD
# ---------------------------------------------------------------------------

def order_list(request):
    orders = Order.objects.select_related('customer').prefetch_related('items__drink').order_by('-order_date')
    return render(request, 'myapp/order_list.html', {'orders': orders})


def _get_form_context():
    """Load all dropdown/checkbox data from DB (satisfies dynamic UI requirement)."""
    return {
        'customers': Customer.objects.all(),
        'drinks': Drink.objects.select_related('category').order_by('category__name', 'name'),
        'toppings': Topping.objects.all(),
        'sugar_choices': OrderItem.SUGAR_CHOICES,
        'ice_choices': OrderItem.ICE_CHOICES,
    }


def order_create(request):
    if request.method == 'POST':
        customer_id = request.POST.get('customer')
        status = request.POST.get('status', 'pending')
        drink_ids = request.POST.getlist('drink_id')

        # Wrap order + items + total in one transaction: a partial write
        # (order saved but items missing, or total out of sync with items)
        # would corrupt reports, so all-or-nothing is required.
        with transaction.atomic():
            customer = get_object_or_404(Customer, pk=customer_id)
            order = Order.objects.create(customer=customer, status=status)
            total = Decimal('0.00')

            for i, drink_id in enumerate(drink_ids):
                drink = get_object_or_404(Drink, pk=drink_id)
                qty = int(request.POST.getlist('quantity')[i] or 1)
                sugar = request.POST.getlist('sugar_level')[i]
                ice = request.POST.getlist('ice_level')[i]
                topping_ids = request.POST.getlist(f'toppings_{i}')

                topping_price = Topping.objects.filter(pk__in=topping_ids).aggregate(
                    total=Sum('price')
                )['total'] or Decimal('0.00')
                subtotal = (drink.base_price + topping_price) * qty

                item = OrderItem.objects.create(
                    order=order,
                    drink=drink,
                    quantity=qty,
                    sugar_level=sugar,
                    ice_level=ice,
                    subtotal=subtotal,
                )
                item.toppings.set(topping_ids)
                total += subtotal

            order.total_price = total
            order.save()

        return redirect('order_list')

    context = _get_form_context()
    context['editing'] = False
    return render(request, 'myapp/order_form.html', context)


def order_edit(request, pk):
    order = get_object_or_404(Order, pk=pk)

    if request.method == 'POST':
        customer_id = request.POST.get('customer')
        status = request.POST.get('status', 'pending')
        drink_ids = request.POST.getlist('drink_id')

        # Edit deletes existing items then re-creates them; without a
        # transaction a crash mid-way would leave the order with no items
        # and a stale total. atomic() rolls back on any error.
        with transaction.atomic():
            order.customer = get_object_or_404(Customer, pk=customer_id)
            order.status = status
            order.items.all().delete()
            total = Decimal('0.00')

            for i, drink_id in enumerate(drink_ids):
                drink = get_object_or_404(Drink, pk=drink_id)
                qty = int(request.POST.getlist('quantity')[i] or 1)
                sugar = request.POST.getlist('sugar_level')[i]
                ice = request.POST.getlist('ice_level')[i]
                topping_ids = request.POST.getlist(f'toppings_{i}')

                topping_price = Topping.objects.filter(pk__in=topping_ids).aggregate(
                    total=Sum('price')
                )['total'] or Decimal('0.00')
                subtotal = (drink.base_price + topping_price) * qty

                item = OrderItem.objects.create(
                    order=order,
                    drink=drink,
                    quantity=qty,
                    sugar_level=sugar,
                    ice_level=ice,
                    subtotal=subtotal,
                )
                item.toppings.set(topping_ids)
                total += subtotal

            order.total_price = total
            order.save()

        return redirect('order_list')

    context = _get_form_context()
    context['editing'] = True
    context['order'] = order
    context['order_items'] = order.items.prefetch_related('toppings').all()
    return render(request, 'myapp/order_form.html', context)


def order_delete(request, pk):
    order = get_object_or_404(Order, pk=pk)
    if request.method == 'POST':
        order.delete()
        return redirect('order_list')
    return render(request, 'myapp/order_confirm_delete.html', {'order': order})


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def report(request):
    # Dynamic dropdown data loaded from DB
    categories = Category.objects.all()
    statuses = Order.STATUS_CHOICES

    orders = None
    stats = None
    top_drinks = None
    top_toppings = None
    filters_applied = False

    if request.GET:
        filters_applied = True
        qs = Order.objects.select_related('customer').prefetch_related('items__drink__category', 'items__toppings')

        start_date = request.GET.get('start_date')
        end_date = request.GET.get('end_date')
        category_id = request.GET.get('category')
        status = request.GET.get('status')

        if start_date:
            qs = qs.filter(order_date__date__gte=start_date)
        if end_date:
            qs = qs.filter(order_date__date__lte=end_date)
        if category_id:
            qs = qs.filter(items__drink__category_id=category_id).distinct()
        if status:
            qs = qs.filter(status=status)

        orders = qs.order_by('-order_date')

        stats = orders.aggregate(
            total_orders=Count('id', distinct=True),
            total_revenue=Sum('total_price'),
            avg_order_value=Avg('total_price'),
        )

        top_drinks = (
            Drink.objects.filter(orderitem__order__in=orders)
            .annotate(order_count=Count('orderitem'))
            .order_by('-order_count')[:5]
        )

        top_toppings = (
            Topping.objects.filter(orderitem__order__in=orders)
            .annotate(order_count=Count('orderitem'))
            .order_by('-order_count')[:5]
        )

    return render(request, 'myapp/report.html', {
        'categories': categories,
        'statuses': statuses,
        'orders': orders,
        'stats': stats,
        'top_drinks': top_drinks,
        'top_toppings': top_toppings,
        'filters_applied': filters_applied,
        'selected_category': request.GET.get('category', ''),
        'selected_status': request.GET.get('status', ''),
        'start_date': request.GET.get('start_date', ''),
        'end_date': request.GET.get('end_date', ''),
    })
