/*
 * Create a use case from the fields in middleware_partials/_use_case_fields.html.
 * Used by the Model Registry ("New use case") and the import dialog on Trained Models.
 *
 *   FedMORE.useCases.create(fieldsEl, {url, csrfToken})
 *     .then(useCase => ...)            // {id, use_case_owner, label, description, url}
 *     .catch(() => ...)                // field errors are already shown in the form
 */
(function () {
    'use strict';

    var CODE_PATTERN = /^[A-Z0-9][A-Z0-9_-]*$/;

    function field(container, name) {
        return container.querySelector('[name="' + name + '"]');
    }

    function read(container) {
        return {
            use_case_owner: field(container, 'use_case_owner').value.trim().toUpperCase(),
            label: field(container, 'label').value.trim(),
            description: field(container, 'description').value.trim()
        };
    }

    function clearErrors(container) {
        container.querySelectorAll('.is-invalid').forEach(function (el) { el.classList.remove('is-invalid'); });
        container.querySelectorAll('[data-error-for]').forEach(function (el) { el.textContent = ''; });
    }

    // errors: {field: "message" | ["message", ...]}; returns the first invalid input
    function showErrors(container, errors) {
        var first = null;
        Object.keys(errors).forEach(function (name) {
            var input = field(container, name);
            var target = container.querySelector('[data-error-for="' + name + '"]');
            var message = [].concat(errors[name]).join(' ');
            if (input && target) {
                input.classList.add('is-invalid');
                target.textContent = message;
                first = first || input;
            }
        });
        // An error that belongs to no field goes under the code field
        var other = errors.detail || errors.non_field_errors || errors.__all__;
        if (other && !first) {
            var codeInput = field(container, 'use_case_owner');
            codeInput.classList.add('is-invalid');
            container.querySelector('[data-error-for="use_case_owner"]').textContent = [].concat(other).join(' ');
            first = codeInput;
        }
        if (first) first.focus();
        return first;
    }

    function validate(data) {
        var errors = {};
        if (!data.use_case_owner) errors.use_case_owner = 'Enter a short code.';
        else if (!CODE_PATTERN.test(data.use_case_owner)) {
            errors.use_case_owner = 'Use only letters, digits, - or _ (no spaces), starting with a letter or digit.';
        }
        if (!data.label) errors.label = 'Enter a name.';
        return errors;
    }

    function reset(container) {
        clearErrors(container);
        container.querySelectorAll('input, textarea').forEach(function (el) { el.value = ''; });
    }

    function create(container, options) {
        clearErrors(container);
        var data = read(container);
        var errors = validate(data);
        if (Object.keys(errors).length) {
            showErrors(container, errors);
            return Promise.reject(errors);
        }
        return fetch(options.url, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': options.csrfToken
            },
            credentials: 'same-origin',
            body: JSON.stringify(data)
        }).then(function (response) {
            return response.json().catch(function () { return {}; }).then(function (body) {
                if (response.ok) return body;
                var failed = body.errors || (body.detail ? { detail: body.detail }
                    : { detail: 'The use case could not be created (error ' + response.status + ').' });
                showErrors(container, failed);
                throw failed;
            });
        }, function () {
            var failed = { detail: 'The server could not be reached. Try again.' };
            showErrors(container, failed);
            throw failed;
        });
    }

    window.FedMORE = window.FedMORE || {};
    window.FedMORE.useCases = { create: create, reset: reset, clearErrors: clearErrors };
})();
