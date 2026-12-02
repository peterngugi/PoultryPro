document.addEventListener("DOMContentLoaded", function () {

    // DISPLAY CURRENT DATE

    const dateElement = document.getElementById("currentDate");

    if (dateElement) {

        const today = new Date();

        dateElement.textContent = today.toLocaleDateString(
            "en-KE",
            {
                weekday: "long",
                year: "numeric",
                month: "long",
                day: "numeric"
            }
        );

    }


    // MOBILE SIDEBAR TOGGLE

    const menuToggle = document.getElementById("menuToggle");

    const sidebar = document.getElementById("sidebar");

    if (menuToggle && sidebar) {

        menuToggle.addEventListener("click", function () {

            sidebar.classList.toggle("open");

        });

    }


    // EGG PRODUCTION CHART

    const chartCanvas = document.getElementById("productionChart");

    if (chartCanvas && typeof Chart !== "undefined") {

        new Chart(chartCanvas, {

            type: "line",

            data: {

                labels: [
                    "Monday",
                    "Tuesday",
                    "Wednesday",
                    "Thursday",
                    "Friday",
                    "Saturday",
                    "Sunday"
                ],

                datasets: [{

                    label: "Eggs Collected",

                    data: [0, 0, 0, 0, 0, 0, 0],

                    borderColor: "#23834d",

                    backgroundColor: "rgba(35, 131, 77, 0.12)",

                    fill: true,

                    tension: 0.4,

                    pointRadius: 4,

                    pointBackgroundColor: "#23834d"

                }]

            },

            options: {

                responsive: true,

                maintainAspectRatio: false,

                plugins: {

                    legend: {
                        display: false
                    }

                },

                scales: {

                    y: {

                        beginAtZero: true,

                        ticks: {
                            precision: 0
                        }

                    }

                }

            }

        });

    }

});