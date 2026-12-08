using System;
using System.Collections.Generic;

namespace Hello.Billing
{
    public class InvoiceCalculator
    {
        private readonly List<decimal> _items = new();

        public void AddItem(decimal price) => _items.Add(price);

        public decimal TotalWithTax(decimal taxRate)
        {
            decimal sum = 0;
            foreach (var item in _items)
                sum += item;
            return Math.Round(sum * (1 + taxRate), 2);
        }
    }

    public static class Program
    {
        public static void Main(string[] args)
        {
            var calc = new InvoiceCalculator();
            calc.AddItem(10.5m);
            calc.AddItem(4.25m);
            Console.WriteLine($"Total: {calc.TotalWithTax(0.2m)}");
        }
    }
}
