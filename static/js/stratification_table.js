
document.addEventListener('DOMContentLoaded', function() {
    const tooltip = document.getElementById('tooltip');
    const buttons = document.querySelectorAll('.select-btn');
    const radios = document.querySelectorAll('.term-radio');
    const riskEstimateBtn = document.getElementById('risk-estimate-btn');
    const patientAnalysisBtn = document.getElementById('patient-analysis-btn');

    // Helper to check if at least one is selected
    function updateRiskEstimateButton() {
      const anySelected = Array.from(buttons).some(btn => btn.classList.contains('selected'));
      riskEstimateBtn.disabled = !anySelected;
    }

    // Initially disable all buttons
    buttons.forEach(btn => {
        btn.disabled = true;
        btn.classList.add('opacity-50');
    });

    // Handle select button clicks
    buttons.forEach(button => {
        button.addEventListener('click', function() {
            if (!this.disabled) {
                this.classList.toggle('selected');
                this.classList.toggle('btn-outline-secondary');
                this.classList.toggle('btn-secondary');
                this.textContent = this.classList.contains('selected') ? 'Selected' : 'Select';
                updateRiskEstimateButton();
            }
        });

    });

    // Handle radio changes
    radios.forEach(radio => {
        radio.addEventListener('change', function() {
            const value = this.value;

            // 🔹 Reset all buttons (disable + remove selections)
            buttons.forEach(btn => {
                btn.disabled = true;
                btn.classList.remove('selected', 'btn-secondary');
                btn.classList.add('btn-outline-dark', 'opacity-50');
                btn.textContent = 'Select';
            });

            // 🔹 Enable allowed buttons based on selection
            const rows = document.querySelectorAll('tbody tr');
            rows.forEach(row => {
                if (value === 'short') {
                    enableButtons(row, [3]);
                } else if (value === 'mid') {
                    enableButtons(row, [3, 4]);
                } else if (value === 'long') {
                    enableButtons(row, [3, 4, 5, 6]);
                }
            });
            updateRiskEstimateButton();
        });
    });

    // Helper to enable specific column buttons in a row
    function enableButtons(row, columns) {
        columns.forEach(col => {
            const cell = row.querySelector(`td:nth-child(${col}) .select-btn`);
            if (cell) {
                cell.disabled = false;
                cell.classList.remove('opacity-50');
                cell.classList.remove('btn-outline-dark');
                cell.classList.add('btn-outline-secondary')
            }
        });
    }


    // 🔹 Handle risk estimate button click
    riskEstimateBtn.addEventListener('click', function() {
        radios.forEach(radio => radio.disabled = true); // disable radios

        buttons.forEach(btn => {
            if (btn.classList.contains('selected')) {
                btn.textContent = 'XX%';   // replace text
                btn.classList.remove('selected', 'btn-secondary', 'select-btn');
                btn.classList.add('btn-outline-secondary', 'prediction-button'); // optional highlight
                btn.disabled = false;

                // 🔹 Remove all previous listeners using cloneNode
                const newBtn = btn.cloneNode(true);
                btn.replaceWith(newBtn);

                // Add click listener: mutually exclusive selection
                newBtn.addEventListener('click', function() {
                    // Deselect all other prediction buttons
                    const allPredictionButtons = document.querySelectorAll('.prediction-button');
                    allPredictionButtons.forEach(pb => {
                        pb.classList.remove('btn-secondary');
                        pb.classList.add('btn-outline-secondary');
                    });

                    // Select this one
                    newBtn.classList.remove('btn-outline-secondary');
                    newBtn.classList.add('btn-secondary');

                    patientAnalysisBtn.disabled = false;
                });

                // 🔹 Tooltip hover
                newBtn.addEventListener('mouseenter', function(e) {
                    tooltip.innerHTML = `
                    <ul>
                        <li>The patient has a XX% risk to experience the outcome in the given time.</li>
                        <li>[X] people from this cohort [N=Y people] experienced a [stroke] within [Z] years of getting [a diagnosis].</li>
                    </ul>
                    `;
                    const rect = newBtn.getBoundingClientRect();
                    tooltip.style.top = (rect.top - tooltip.offsetHeight - 5 + window.scrollY) + 'px';
                    tooltip.style.left = (rect.left + rect.width/2 - tooltip.offsetWidth/2 + window.scrollX) + 'px';
                    tooltip.style.opacity = 1;
                });

                newBtn.addEventListener('mouseleave', function() {
                    tooltip.style.opacity = 0;
                });

            } else {
                // remove other buttons
                btn.remove();
            }
        });
        // Optionally disable risk button after click
        riskEstimateBtn.remove();
        patientAnalysisBtn.classList.remove('d-none');
    });
});
