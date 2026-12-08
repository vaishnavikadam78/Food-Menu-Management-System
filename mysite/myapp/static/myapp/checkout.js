var quantityInputs = document.querySelectorAll(".quantity-input");
var totalPrice = document.getElementById("total-price");

function updateTotal() {
    var total = 0;

    quantityInputs.forEach(function (input) {
        var price = Number(input.dataset.price);
        var quantity = Number(input.value) || 0;
        total += price * quantity;
    });

    totalPrice.textContent = "$" + total.toFixed(2);
}

quantityInputs.forEach(function (input) {
    input.addEventListener("input", updateTotal);
});

updateTotal();
